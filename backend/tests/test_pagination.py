import json
import os
import uuid
from datetime import date
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from app.db import engine
from app.ingestion import LOCK, run_ingestion

pytestmark = pytest.mark.skipif(os.getenv('TEST_POSTGRES') != '1', reason='Requires disposable Postgres')


@pytest.mark.asyncio
@pytest.mark.parametrize('ending', ['204', 'empty_final', 'shrunk', 'empty_first', 'valid', 'no_results'])
async def test_pagination_contract(monkeypatch, ending):
    job = uuid.uuid4()
    key = 'pagination-' + str(job)
    calls = []
    conn = engine.connect()
    conn.execute(text('SELECT pg_advisory_lock(:k)'), {'k': LOCK + 4})
    monkeypatch.setattr('app.ingestion.LOCK', LOCK + 4)
    with engine.begin() as c:
        c.execute(text("INSERT INTO ingestao_log(id,uf,data_inicial,data_final,status) VALUES (:id,'ZZ','2025-12-01','2025-12-01','executando')"), {'id': job})
    source = json.loads((Path(__file__).resolve().parents[2] / 'docs/evidence/licitacoes-am-2025-12-01.json').read_text())[0]
    item = {'numeroControlePNCP': key, 'objetoCompra': source['objeto'], 'unidadeOrgao': {'ufSigla': 'ZZ'}, 'modalidadeId': 6, 'dataPublicacaoPncp': '2025-12-01', 'valorTotalEstimado': None}

    async def get(self, url, *, params, **kwargs):
        page = params['pagina']
        calls.append((params['codigoModalidadeContratacao'], page))
        if ending == 'no_results' or (page == 2 and ending == '204'):
            return httpx.Response(204, request=httpx.Request('GET', url))
        rows = [item, item]
        total = 2
        if ending == 'empty_first' or (page == 2 and ending == 'empty_final'):
            rows = []
        if page == 2 and ending == 'shrunk':
            total = 1
        return httpx.Response(200, json={'data': rows, 'totalPaginas': total}, request=httpx.Request('GET', url))

    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    try:
        await run_ingestion(job, 'ZZ', date(2025, 12, 1), date(2025, 12, 1), conn)
        with engine.connect() as c:
            result = c.execute(text('SELECT status,erro FROM ingestao_log WHERE id=:id'), {'id': job}).one()
            expected = 'sucesso' if ending in ('valid', 'no_results') else 'erro'
            assert result.status == expected, result
            if expected == 'erro':
                assert 'pagina' in result.erro.lower() or 'página' in result.erro.lower()
            stored = c.execute(text('SELECT valor_total_estimado FROM licitacoes WHERE numero_controle_pncp=:k'), {'k': key}).all()
            assert stored == ([] if ending in ('empty_first', 'no_results') else [(None,)])
            assert c.execute(text('SELECT pg_try_advisory_lock(:k)'), {'k': LOCK + 4}).scalar()
            c.execute(text('SELECT pg_advisory_unlock(:k)'), {'k': LOCK + 4})
        assert max(p for _, p in calls) <= 2
    finally:
        with engine.begin() as c:
            c.execute(text('DELETE FROM ingestao_paginas WHERE job_id=:id'), {'id': job})
            c.execute(text('DELETE FROM ingestao_log WHERE id=:id'), {'id': job})
            c.execute(text('DELETE FROM licitacoes WHERE numero_controle_pncp=:k'), {'k': key})


@pytest.mark.parametrize('direction', ['ASC', 'DESC'])
def test_snapshot_sql_offset_boundaries(direction):
    # SQL contract only: public search API remains a future stage.
    snapshot = json.loads((Path(__file__).resolve().parents[2] / 'docs/evidence/licitacoes-am-2025-12-01.json').read_text())
    from app.ingestion import upsert_page
    keys = []
    try:
        for i, source in enumerate(snapshot[:6]):
            key = 'offset-' + str(uuid.uuid4())
            keys.append(key)
            upsert_page([dict(numero_controle_pncp=key, objeto=source['objeto'], uf='ZZ', modalidade_codigo=6, data_publicacao=date(2025, 12, 1), valor_total_estimado=None if i >= 4 else i // 2)])
        with engine.connect() as c:
            query = f'SELECT id,valor_total_estimado FROM licitacoes WHERE numero_controle_pncp = ANY(:keys) ORDER BY valor_total_estimado {direction} NULLS LAST,id {direction}'
            full = c.execute(text(query), {'keys': keys}).all()
            expected_values = [0, 0, 1, 1, None, None] if direction == 'ASC' else [1, 1, 0, 0, None, None]
            assert [r.valor_total_estimado for r in full] == expected_values
            for start in (0, 2, 4):
                ids = [r.id for r in full[start:start + 2]]
                assert ids == sorted(ids, reverse=direction == 'DESC')
            for offset in [0, 1, 2, 3, 4, 5, 6, 7]:
                rows = c.execute(text(query + ' LIMIT 2 OFFSET :offset'), {'keys': keys, 'offset': offset}).all()
                assert rows == full[offset:offset + 2]
            assert len({r.id for r in full}) == 6
    finally:
        with engine.begin() as c:
            c.execute(text('DELETE FROM licitacoes WHERE numero_controle_pncp = ANY(:keys)'), {'keys': keys})
