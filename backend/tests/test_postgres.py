import os
import uuid
from datetime import date
from decimal import Decimal

import pytest
from app.db import engine
from app.ingestion import upsert_page
from app.seed import seed
from sqlalchemy import text

pytestmark = pytest.mark.skipif(
    os.getenv("TEST_POSTGRES") != "1",
    reason="Use TEST_POSTGRES=1 with migrated disposable Postgres16",
)


def test_seed_checksum_and_repeatability():
    seed()
    result = seed()
    assert all(not r["alterado"] for r in result)
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM municipios_ibge")).scalar() > 5500
        assert c.execute(text("SELECT count(*) FROM modalidades")).scalar() == 13


def test_upsert_trigger_null_and_update():
    key = "test-" + str(uuid.uuid4())
    row = dict(
        numero_controle_pncp=key,
        objeto="Aquisição de embarcações",
        uf="AM",
        modalidade_codigo=6,
        data_publicacao=date(2025, 12, 1),
        valor_total_estimado=None,
    )
    try:
        new, updated, _ = upsert_page([row])
        assert (new, updated) == (1, 0)
        assert upsert_page([row])[:2] == (0, 0)
        with engine.connect() as c:
            found = c.execute(
                text(
                    "SELECT valor_total_estimado,search_vector @@ plainto_tsquery('portuguese',unaccent('embarcações')) FROM licitacoes WHERE numero_controle_pncp=:k"
                ),
                {"k": key},
            ).one()
            assert found == (None, True)
        row["valor_total_estimado"] = Decimal("12.34")
        row["objeto"] = "Computadores"
        assert upsert_page([row])[:2] == (0, 1)
        with engine.connect() as c:
            assert c.execute(
                text(
                    "SELECT search_vector @@ plainto_tsquery('portuguese','computador') FROM licitacoes WHERE numero_controle_pncp=:k"
                ),
                {"k": key},
            ).scalar()
    finally:
        with engine.begin() as c:
            c.execute(
                text("DELETE FROM licitacoes WHERE numero_controle_pncp=:k"), {"k": key}
            )


def test_advisory_lock_session_excludes_other_session():
    from app.ingestion import LOCK as REAL_LOCK

    LOCK = REAL_LOCK + 1
    with engine.connect() as a, engine.connect() as b:
        assert a.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK}).scalar()
        try:
            assert not b.execute(
                text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK}
            ).scalar()
        finally:
            a.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK})


def test_snapshot_67_repeat_preserves_ids_and_nulls():
    import json
    from pathlib import Path
    snapshot = json.loads((Path(__file__).resolve().parents[2] / 'docs/evidence/licitacoes-am-2025-12-01.json').read_text())
    prefix = 'snapshot-' + str(uuid.uuid4())
    rows = [dict(numero_controle_pncp=prefix + '-' + str(i), objeto=r['objeto'], uf='AM', modalidade_codigo=r['modalidade_codigo'], data_publicacao=date.fromisoformat(r['data_publicacao']), valor_total_estimado=Decimal(r['valor_total_estimado']) if r['valor_total_estimado'] is not None else None) for i, r in enumerate(snapshot)]
    try:
        assert len(rows) == 67
        assert upsert_page(rows)[:2] == (67, 0)
        with engine.connect() as c:
            before = c.execute(text('SELECT id,numero_controle_pncp,valor_total_estimado FROM licitacoes WHERE numero_controle_pncp LIKE :p ORDER BY numero_controle_pncp'), {'p': prefix + '%'}).all()
        assert upsert_page(rows)[:2] == (0, 0)
        with engine.connect() as c:
            assert c.execute(text('SELECT id,numero_controle_pncp,valor_total_estimado FROM licitacoes WHERE numero_controle_pncp LIKE :p ORDER BY numero_controle_pncp'), {'p': prefix + '%'}).all() == before
    finally:
        with engine.begin() as c:
            c.execute(text('DELETE FROM licitacoes WHERE numero_controle_pncp LIKE :p'), {'p': prefix + '%'})
