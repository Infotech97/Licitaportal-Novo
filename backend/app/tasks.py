"""Persistent page attempts. HTTP payloads remain complete; secret headers do not."""
import json
import uuid
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

import httpx
from sqlalchemy import text

from app.db import engine

current_trace = ContextVar('ingestion_trace', default=None)


def safe_headers(headers):
    return {k: v for k, v in headers.items()
            if not any(s in k.lower() for s in ('auth', 'token', 'cookie', 'key', 'secret', 'password', 'credential'))}


def error_type(exc):
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return 'rate_limit' if code == 429 else 'upstream_5xx' if code >= 500 else 'requisicao_4xx'
    if isinstance(exc, httpx.TimeoutException):
        return 'timeout'
    if isinstance(exc, httpx.NetworkError):
        return 'rede'
    return 'resposta_invalida' if isinstance(exc, (ValueError, KeyError, TypeError)) else 'interno'


class PageTrace:
    def __init__(self, job, uf, modality, page, params, url):
        self.job, self.uf, self.modality, self.page = job, uf, modality, page
        parts = urlsplit(url)
        self.request = {'method': 'GET', 'url': urlunsplit((parts.scheme, parts.netloc.rsplit('@', 1)[-1], parts.path, '', '')), 'params': params, 'headers': {}}
        self.last_status = None
        self.id = None
        self.attempt = 0
        self.start(1)

    def start(self, attempt):
        if self.attempt == attempt:
            return
        self.id, self.attempt = uuid.uuid4(), attempt
        with engine.begin() as c:
            c.execute(text('''INSERT INTO ingestao_tarefas
                (id,job_id,uf,modalidade,pagina,tentativa,estado,request)
                VALUES (:id,:job,:uf,:mod,:page,:attempt,'executando',CAST(:request AS jsonb))'''),
                dict(id=self.id, job=self.job, uf=self.uf, mod=self.modality, page=self.page,
                     attempt=attempt, request=json.dumps(self.request)))

    def request_headers(self, headers):
        self.request['headers'] = safe_headers(headers)
        with engine.begin() as c:
            c.execute(text('UPDATE ingestao_tarefas SET request=CAST(:request AS jsonb) WHERE id=:id'),
                      dict(id=self.id, request=json.dumps(self.request)))

    def response(self, response):
        self.last_status = response.status_code
        try:
            body = response.json()
        except ValueError:
            body = response.text
        # Test transports may return responses without a bound request.
        try:
            self.request['headers'] = safe_headers(response.request.headers)
        except RuntimeError:
            pass
        with engine.begin() as c:
            c.execute(text('''UPDATE ingestao_tarefas SET http_status=:status,
                request=CAST(:request AS jsonb), response=CAST(:response AS jsonb), estado='recebida'
                WHERE id=:id'''), dict(id=self.id, status=response.status_code,
                request=json.dumps(self.request), response=json.dumps({'headers': safe_headers(response.headers), 'body': body})))

    def finish(self, state, kind=None, delay=None):
        next_at = datetime.now(timezone.utc) + timedelta(seconds=max(0, delay)) if delay is not None else None
        with engine.begin() as c:
            c.execute(text('''UPDATE ingestao_tarefas SET estado=:state, erro_tipo=:kind,
                proxima_tentativa_em=COALESCE(:next,proxima_tentativa_em), finalizado_em=now() WHERE id=:id'''),
                dict(id=self.id, state=state, kind=kind, next=next_at))


def reconcile_interrupted(connection):
    """Called under the ingestion lock, in the same transaction as job recovery."""
    connection.execute(text("""UPDATE ingestao_tarefas t SET estado='interrompida',
        finalizado_em=now(),proxima_tentativa_em=NULL
        FROM ingestao_log j WHERE j.id=t.job_id AND j.status='interrompida'
        AND t.estado IN ('executando','recebida','retry')
        AND NOT EXISTS (SELECT 1 FROM ingestao_tarefas newer
            WHERE newer.job_id=t.job_id AND newer.modalidade=t.modalidade
            AND newer.pagina=t.pagina AND newer.tentativa>t.tentativa)"""))
