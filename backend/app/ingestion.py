import asyncio
import json
import logging
import random
import time
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime

import httpx
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.db import engine, table
from app.tasks import PageTrace, current_trace, error_type

LOCK = 74201937
logger = logging.getLogger("ingestion")


def normalize(item: dict) -> dict:
    org = item.get("orgaoEntidade") or {}
    unit = item.get("unidadeOrgao") or {}

    def day(value):
        return date.fromisoformat(value[:10]) if value else None

    def instant(value):
        if not value:
            return None
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        # PNCP timestamps without an offset are retained as Brasília local time.
        from zoneinfo import ZoneInfo

        return (
            d.replace(tzinfo=ZoneInfo("America/Sao_Paulo")) if d.tzinfo is None else d
        )

    number = item["numeroControlePNCP"]
    cnpj = org.get("cnpj")
    return dict(
        numero_controle_pncp=number,
        objeto=item["objetoCompra"],
        uf=unit["ufSigla"],
        codigo_municipio_ibge=int(unit["codigoIbge"])
        if unit.get("codigoIbge")
        else None,
        municipio_nome=unit.get("municipioNome"),
        orgao_cnpj=cnpj,
        orgao_nome=org.get("razaoSocial"),
        modalidade_codigo=item["modalidadeId"],
        modalidade_nome=item.get("modalidadeNome"),
        valor_total_estimado=Decimal(str(item["valorTotalEstimado"]))
        if item.get("valorTotalEstimado") is not None
        else None,
        data_publicacao=day(item["dataPublicacaoPncp"]),
        data_abertura_proposta=day(item.get("dataAberturaProposta")),
        data_encerramento_proposta=day(item.get("dataEncerramentoProposta")),
        abertura_original=instant(item.get("dataAberturaProposta")),
        encerramento_original=instant(item.get("dataEncerramentoProposta")),
        link_pncp=f"https://pncp.gov.br/app/editais/{cnpj}/{item.get('anoCompra')}/{item.get('sequencialCompra')}",
    )


async def fetch_page(client: httpx.AsyncClient, params: dict) -> dict:
    trace = current_trace.get()
    for attempt in range(3):
        if trace:
            trace.start(attempt + 1)
        try:
            if trace:
                trace.request_headers(getattr(client, 'headers', {}))
            response = await client.get(
                settings.pncp_base_url + "/contratacoes/publicacao",
                params=params,
                timeout=60,
            )
            if trace:
                trace.response(response)
            if response.status_code == 204:
                return {"data": [], "totalPaginas": 0}
            if response.status_code == 429 or response.status_code >= 500:
                header = response.headers.get("Retry-After")
                if header:
                    try:
                        delay = float(header)
                    except ValueError:
                        delay = max(
                            0,
                            (
                                parsedate_to_datetime(header)
                                - datetime.now(timezone.utc)
                            ).total_seconds(),
                        )
                else:
                    delay = 2**attempt + random.random()
                if trace:
                    trace.finish('retry', 'rate_limit' if response.status_code == 429 else 'upstream_5xx', delay)
                if attempt == 2:
                    response.raise_for_status()
                if delay > 120:
                    raise RuntimeError(
                        "Retry-After excede limite operacional; tente mais tarde"
                    )
                await asyncio.sleep(max(0, delay))
                continue
            response.raise_for_status()
            payload = response.json()
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("data"), list)
                or not isinstance(payload.get("totalPaginas"), int)
            ):
                raise ValueError("Resposta PNCP inválida")
            return payload
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            if trace:
                try:
                    trace.request_headers(exc.request.headers)
                except RuntimeError:
                    pass
                trace.finish('erro' if attempt == 2 else 'retry', error_type(exc), None if attempt == 2 else 2**attempt)
            if attempt == 2:
                raise
            await asyncio.sleep(2**attempt + random.random())
    raise RuntimeError("Tentativas esgotadas")


def upsert_page(rows: list[dict]) -> tuple[int, int, float]:
    started = time.perf_counter()
    records = list({r["numero_controle_pncp"]: r for r in rows}.values())
    if not records:
        return 0, 0, (time.perf_counter() - started) * 1000
    target = table("licitacoes")
    keys = [r["numero_controle_pncp"] for r in records]
    with engine.begin() as conn:
        previous = {
            r["numero_controle_pncp"]: dict(r)
            for r in conn.execute(
                select(target).where(target.c.numero_controle_pncp.in_(keys))
            ).mappings()
        }
        changed = [
            r
            for r in records
            if r["numero_controle_pncp"] not in previous
            or any(previous[r["numero_controle_pncp"]][k] != v for k, v in r.items())
        ]
        if changed:
            stmt = insert(target).values([dict(id=uuid.uuid4(), **r) for r in changed])
            updates = {
                k: stmt.excluded[k] for k in records[0] if k != "numero_controle_pncp"
            }
            updates["atualizado_em"] = text("now()")
            conn.execute(
                stmt.on_conflict_do_update(
                    index_elements=["numero_controle_pncp"], set_=updates
                )
            )
    new = sum(r["numero_controle_pncp"] not in previous for r in changed)
    return new, len(changed) - new, (time.perf_counter() - started) * 1000


async def run_ingestion(job_id, uf, start, end, lock_connection):
    counts = {"paginas": 0, "registros": 0, "novos": 0, "atualizados": 0}
    begin = time.monotonic()
    status = "erro"
    error = None
    trace = None
    try:
        with engine.connect() as c:
            modalities = list(
                c.execute(
                    text("SELECT codigo FROM modalidades ORDER BY codigo")
                ).scalars()
            )
        async with httpx.AsyncClient() as client:
            for modality in modalities:
                page = 1
                expected_pages = None
                while True:
                    params = {
                        "uf": uf, "codigoModalidadeContratacao": modality,
                        "pagina": page, "tamanhoPagina": 50,
                        "dataInicial": start.strftime("%Y%m%d"),
                        "dataFinal": end.strftime("%Y%m%d"),
                    }
                    trace = None
                    trace = PageTrace(job_id, uf, modality, page, params,
                                      settings.pncp_base_url + "/contratacoes/publicacao")
                    token = current_trace.set(trace)
                    try:
                        payload = await fetch_page(client, params)
                    finally:
                        current_trace.reset(token)
                    total_pages = payload["totalPaginas"]
                    if total_pages < 0 or total_pages > 10000:
                        raise ValueError("Total de páginas fora do limite operacional")
                    if expected_pages is None:
                        expected_pages = total_pages
                    elif total_pages != expected_pages:
                        raise ValueError("Total de páginas inconsistente com o informado anteriormente")
                    if not payload["data"]:
                        if page != 1 or total_pages > 1:
                            raise ValueError("Página vazia antes de completar as páginas informadas")
                    elif total_pages < page:
                        raise ValueError("Página com resultados além do total informado")
                    rows = [normalize(x) for x in payload["data"]]
                    if any(r["uf"] != uf for r in rows):
                        raise ValueError("PNCP retornou UF divergente")
                    # Finish the bounded database transaction before cancellation can release the lock.
                    new, updated, duration = upsert_page(rows)
                    counts["paginas"] += 1
                    counts["registros"] += len(rows)
                    counts["novos"] += new
                    counts["atualizados"] += updated
                    with engine.begin() as c:
                        c.execute(
                            text(
                                "INSERT INTO ingestao_paginas VALUES (:job,:mod,:pagina,:registros,:duracao)"
                            ),
                            dict(
                                job=job_id,
                                mod=modality,
                                pagina=page,
                                registros=len(rows),
                                duracao=duration,
                            ),
                        )
                        c.execute(
                            text(
                                "UPDATE ingestao_log SET modalidade_codigo=:mod,paginas_processadas=:paginas,registros_lidos=:registros,registros_novos=:novos,registros_atualizados=:atualizados WHERE id=:id"
                            ),
                            dict(id=job_id, mod=modality, **counts),
                        )
                    logger.info(
                        json.dumps(
                            dict(
                                uf=uf,
                                modalidade=modality,
                                paginas=page,
                                registros=len(rows),
                                duracao=round(duration / 1000, 6),
                                status="pagina_concluida",
                                job_id=str(job_id),
                            )
                        )
                    )
                    trace.finish('sucesso')
                    trace = None
                    if page >= expected_pages:
                        break
                    if not rows:
                        raise ValueError("Página vazia antes do fim informado")
                    page += 1
                    if page > 10000:
                        raise ValueError("Limite operacional de páginas excedido")
        status = "sucesso"
    except asyncio.CancelledError:
        status = "interrompida"
        error = "Processo encerrado antes da conclusão"
        if trace:
            trace.finish('interrompida')
        raise
    except Exception as exc:
        if trace:
            kind = error_type(exc)
            if isinstance(exc, RuntimeError) and str(exc).startswith('Retry-After'):
                kind = 'rate_limit' if trace.last_status == 429 else 'upstream_5xx'
            trace.finish('erro', kind)
        error = f"{type(exc).__name__}: {str(exc)[:500]}"
    finally:
        try:
            with engine.begin() as c:
                c.execute(
                    text(
                        "UPDATE ingestao_log SET status=:status,erro=:erro,finalizado_em=now() WHERE id=:id"
                    ),
                    dict(id=job_id, status=status, erro=error),
                )
        finally:
            try:
                lock_connection.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK}
                )
            finally:
                lock_connection.close()
        logger.info(
            json.dumps(
                dict(
                    uf=uf,
                    modalidade=None,
                    **counts,
                    duracao=round(time.monotonic() - begin, 3),
                    status=status,
                    erro=error,
                    job_id=str(job_id),
                )
            )
        )

        if status != 'interrompida':
            try:
                from app.admin.alerts import detect_alerts
                from app.admin.notifications import notify_pending

                await asyncio.to_thread(detect_alerts, job_id)
                await asyncio.to_thread(notify_pending)
            except Exception:
                logger.exception("Falha ao processar alertas; tarefas preservadas para reprocessamento")
