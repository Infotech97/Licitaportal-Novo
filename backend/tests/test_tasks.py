import os
import uuid
from datetime import date

import httpx
import pytest
from sqlalchemy import text
from app.db import engine
from app.ingestion import run_ingestion, LOCK
from app.tasks import PageTrace, current_trace

pytestmark = pytest.mark.skipif(os.getenv('TEST_POSTGRES') != '1', reason='Requires migrated disposable Postgres')


@pytest.fixture
def job():
    key = uuid.uuid4()
    with engine.begin() as c:
        c.execute(text("INSERT INTO ingestao_log(id,uf,data_inicial,data_final,status) VALUES (:id,'ZZ','2025-01-01','2025-01-01','executando')"), {'id': key})
    yield key
    with engine.begin() as c:
        c.execute(text('DELETE FROM ingestao_paginas WHERE job_id=:id'), {'id': key})
        c.execute(text('DELETE FROM ingestao_log WHERE id=:id'), {'id': key})
        c.execute(text('DELETE FROM licitacoes WHERE numero_controle_pncp LIKE :k'), {'k': str(key) + '%'})


@pytest.mark.asyncio
async def test_retry_trace_complete_body_and_secrets(job, monkeypatch):
    from app.ingestion import fetch_page
    trace = PageTrace(job, 'ZZ', 6, 1, {'pagina': 1}, 'https://pncp.gov.br/api/test')
    token = current_trace.set(trace)
    requests = []
    async def no_wait(*args):
        pass
    monkeypatch.setattr('app.ingestion.asyncio.sleep', no_wait)
    def handler(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(429, headers={'Retry-After': '2', 'Set-Cookie': 'private'}, json={'reason': 'slow'})
        return httpx.Response(200, json={'data': [], 'totalPaginas': 1, 'tail': 'x' * 20000})
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), headers={'Authorization': 'private', 'X-Api-Key': 'private', 'Cookie': 'private'}) as client:
            await fetch_page(client, {'pagina': 1})
        trace.finish('sucesso')
        with engine.connect() as c:
            rows = c.execute(text('SELECT * FROM ingestao_tarefas WHERE job_id=:id ORDER BY tentativa'), {'id': job}).mappings().all()
        assert len(rows) == 2
        assert rows[0]['estado'] == 'retry'
        assert rows[0]['erro_tipo'] == 'rate_limit'
        assert rows[0]['proxima_tentativa_em'] is not None
        assert rows[0]['response']['headers']['retry-after'] == '2'
        assert rows[1]['response']['body']['tail'] == 'x' * 20000
        assert 'private' not in str(rows)
    finally:
        current_trace.reset(token)


@pytest.mark.asyncio
async def test_ingestion_finalizer_detects_invalid_second_page(job, monkeypatch):
    monkeypatch.setattr('app.ingestion.LOCK', LOCK + 10)
    conn = engine.connect()
    conn.execute(text('SELECT pg_advisory_lock(:k)'), {'k': LOCK + 10})
    def response(self, url, *, params, **kwargs):
        if params['pagina'] == 2:
            return httpx.Response(204, request=httpx.Request('GET', url))
        return httpx.Response(200, request=httpx.Request('GET', url), json={'totalPaginas': 2, 'data': [{'numeroControlePNCP': str(job), 'objetoCompra': 'Teste', 'unidadeOrgao': {'ufSigla': 'ZZ'}, 'modalidadeId': 6, 'dataPublicacaoPncp': '2025-01-01'}]})
    async def get(*args, **kwargs):
        return response(*args, **kwargs)
    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    await run_ingestion(job, 'ZZ', date(2025, 1, 1), date(2025, 1, 1), conn)
    with engine.connect() as c:
        tasks = c.execute(text('SELECT pagina,estado FROM ingestao_tarefas WHERE job_id=:id ORDER BY pagina'), {'id': job}).all()
        assert tasks == [(1, 'sucesso'), (2, 'erro')]
        assert c.execute(text('SELECT count(*) FROM alertas_tarefas a JOIN ingestao_tarefas t ON a.tarefa_id=t.id WHERE t.job_id=:id'), {'id': job}).scalar() == 1
        assert c.execute(text('SELECT count(*) FROM licitacoes WHERE numero_controle_pncp=:id'), {'id': str(job)}).scalar() == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('failure,kind,attempts', [('429','rate_limit',3), ('500','upstream_5xx',3), ('400','requisicao_4xx',1), ('timeout','timeout',3), ('network','rede',3), ('invalid','resposta_invalida',1)])
async def test_definitive_failures_classified(job, monkeypatch, failure, kind, attempts):
    monkeypatch.setattr('app.ingestion.LOCK', LOCK + 11)
    conn = engine.connect()
    conn.execute(text('SELECT pg_advisory_lock(:k)'), {'k': LOCK + 11})
    async def no_wait(*args):
        pass
    monkeypatch.setattr('app.ingestion.asyncio.sleep', no_wait)
    async def get(self, url, **kwargs):
        request = httpx.Request('GET', url)
        if failure == 'timeout':
            raise httpx.ReadTimeout('timeout', request=request)
        if failure == 'network':
            raise httpx.ConnectError('network', request=request)
        if failure == 'invalid':
            return httpx.Response(200, json={'invalid': True}, request=request)
        return httpx.Response(int(failure), headers={'Retry-After': '0'}, request=request)
    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    await run_ingestion(job, 'ZZ', date(2025, 1, 1), date(2025, 1, 1), conn)
    with engine.connect() as c:
        rows = c.execute(text('SELECT estado,erro_tipo FROM ingestao_tarefas WHERE job_id=:id ORDER BY tentativa'), {'id': job}).all()
        assert rows == [('retry', kind)] * (attempts - 1) + [('erro', kind)]
        assert c.execute(text('SELECT count(*) FROM alertas_tarefas a JOIN ingestao_tarefas t ON t.id=a.tarefa_id WHERE t.job_id=:id'), {'id': job}).scalar() == 1


@pytest.mark.asyncio
async def test_empty_success_creates_tasks_without_alerts(job, monkeypatch):
    monkeypatch.setattr('app.ingestion.LOCK', LOCK + 12)
    conn = engine.connect()
    conn.execute(text('SELECT pg_advisory_lock(:k)'), {'k': LOCK + 12})
    async def get(self, url, **kwargs):
        return httpx.Response(204, request=httpx.Request('GET', url))
    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    await run_ingestion(job, 'ZZ', date(2025, 1, 1), date(2025, 1, 1), conn)
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM ingestao_tarefas WHERE job_id=:id AND estado='sucesso'"), {'id': job}).scalar() == 13
        assert c.execute(text('SELECT count(*) FROM alertas_tarefas a JOIN ingestao_tarefas t ON t.id=a.tarefa_id WHERE t.job_id=:id'), {'id': job}).scalar() == 0


@pytest.mark.asyncio
async def test_503_long_retry_after_remains_critical(job, monkeypatch):
    monkeypatch.setattr('app.ingestion.LOCK', LOCK + 13)
    conn = engine.connect()
    conn.execute(text('SELECT pg_advisory_lock(:k)'), {'k': LOCK + 13})
    async def get(self, url, **kwargs):
        return httpx.Response(503, headers={'Retry-After': '3600'}, request=httpx.Request('GET', url))
    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    await run_ingestion(job, 'ZZ', date(2025, 1, 1), date(2025, 1, 1), conn)
    with engine.connect() as c:
        row = c.execute(text('SELECT erro_tipo,proxima_tentativa_em FROM ingestao_tarefas WHERE job_id=:id'), {'id': job}).one()
        assert row.erro_tipo == 'upstream_5xx'
        assert row.proxima_tentativa_em is not None
        assert c.execute(text('SELECT severidade FROM alertas_admin a JOIN alertas_tarefas at ON at.alerta_id=a.id JOIN ingestao_tarefas t ON t.id=at.tarefa_id WHERE t.job_id=:id'), {'id': job}).scalar() == 'critical'


@pytest.mark.asyncio
async def test_timeout_keeps_safe_request_headers(job, monkeypatch):
    from app.ingestion import fetch_page
    trace = PageTrace(job, 'ZZ', 6, 1, {'pagina': 1}, 'https://pncp.gov.br/api/test')
    token = current_trace.set(trace)
    async def no_wait(*args):
        pass
    monkeypatch.setattr('app.ingestion.asyncio.sleep', no_wait)
    def timeout(request):
        raise httpx.ReadTimeout('timeout', request=request)
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(timeout), headers={'X-Correlation-Id': 'trace-123', 'Authorization': 'secret'}) as client:
            with pytest.raises(httpx.ReadTimeout):
                await fetch_page(client, {'pagina': 1})
        with engine.connect() as c:
            rows = c.execute(text('SELECT request FROM ingestao_tarefas WHERE job_id=:id'), {'id': job}).scalars().all()
        assert len(rows) == 3
        assert all(r['headers'].get('x-correlation-id') == 'trace-123' for r in rows)
        assert 'secret' not in str(rows)
    finally:
        current_trace.reset(token)


def test_restart_reconciles_pending_task(job, monkeypatch):
    from app.ingestor import app
    from fastapi.testclient import TestClient
    trace = PageTrace(job, 'ZZ', 6, 1, {'pagina': 1}, 'https://pncp.gov.br/api/test')
    monkeypatch.setattr('app.ingestor.LOCK', LOCK + 14)
    monkeypatch.setattr('app.ingestor.settings.scheduler_enabled', False)
    with TestClient(app):
        pass
    with engine.connect() as c:
        assert c.execute(text('SELECT estado FROM ingestao_tarefas WHERE id=:id'), {'id': trace.id}).scalar() == 'interrompida'
