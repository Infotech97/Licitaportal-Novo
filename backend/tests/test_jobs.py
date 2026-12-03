import uuid
from datetime import date
from unittest.mock import patch

import httpx
import pytest
from app.config import settings
from app.db import engine
from app.ingestion import LOCK, run_ingestion
from app.ingestor import health
from fastapi.testclient import TestClient
from sqlalchemy import text


@pytest.mark.asyncio
async def test_backend_authenticates_and_delegates(monkeypatch):
    from app.main import app

    monkeypatch.setattr(settings, "admin_token", "admin")
    monkeypatch.setattr(settings, "internal_token", "internal")
    captured = []

    class Client:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def post(self, url, **kwargs):
            captured.append(kwargs)
            return httpx.Response(
                202,
                json={"job_id": "example", "status_url": "/api/ingestao/jobs/example"},
            )

    with patch("app.main.httpx.AsyncClient", Client):
        client = TestClient(app)
        assert client.post("/api/admin/ingestao?uf=AM").status_code == 401
        response = client.post(
            "/api/admin/ingestao?uf=AM", headers={"X-Admin-Token": "admin"}
        )
        assert response.status_code == 202 and response.json()["job_id"] == "example"
        assert captured[0]["headers"]["X-Internal-Token"] == "internal"


@pytest.mark.skipif(
    __import__("os").getenv("TEST_POSTGRES") != "1",
    reason="Requires migrated disposable Postgres",
)
@pytest.mark.asyncio
async def test_multi_page_failure_retains_data_and_releases_lock(monkeypatch):
    job = uuid.uuid4()
    key = "test-" + str(job)
    conn = engine.connect()
    # Dedicated test lock avoids interfering with real one-UF proof.
    monkeypatch.setattr(
        __import__("app.ingestion", fromlist=["LOCK"]), "LOCK", LOCK + 2
    )
    conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": LOCK + 2})
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO ingestao_log(id,uf,data_inicial,data_final,status) VALUES (:id,'ZZ','2025-01-01','2025-01-01','executando')"
            ),
            {"id": job},
        )
    calls = []

    async def pages(client, params):
        calls.append(params["pagina"])
        if params["pagina"] == 2:
            raise httpx.ReadTimeout("timeout de teste")
        return {
            "data": [
                {
                    "numeroControlePNCP": key,
                    "objetoCompra": "Material de teste",
                    "orgaoEntidade": {},
                    "unidadeOrgao": {"ufSigla": "ZZ"},
                    "modalidadeId": 1,
                    "dataPublicacaoPncp": "2025-01-01",
                }
            ],
            "totalPaginas": 2,
        }

    monkeypatch.setattr("app.ingestion.fetch_page", pages)
    try:
        await run_ingestion(job, "ZZ", date(2025, 1, 1), date(2025, 1, 1), conn)
        with engine.connect() as c:
            row = c.execute(
                text("SELECT status,registros_novos FROM ingestao_log WHERE id=:id"),
                {"id": job},
            ).one()
            assert row == ("erro", 1)
            assert (
                c.execute(
                    text(
                        "SELECT count(*) FROM licitacoes WHERE numero_controle_pncp=:k"
                    ),
                    {"k": key},
                ).scalar()
                == 1
            )
            assert c.execute(
                text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK + 2}
            ).scalar()
            c.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK + 2})
        assert calls == [1, 2]
    finally:
        with engine.begin() as c:
            c.execute(
                text("DELETE FROM licitacoes WHERE numero_controle_pncp=:k"), {"k": key}
            )
            c.execute(
                text("DELETE FROM ingestao_paginas WHERE job_id=:id"), {"id": job}
            )
            c.execute(text("DELETE FROM ingestao_log WHERE id=:id"), {"id": job})


@pytest.mark.skipif(
    __import__("os").getenv("TEST_POSTGRES") != "1",
    reason="Requires migrated disposable Postgres",
)
def test_health_fresh_stale_and_database_down(monkeypatch):
    monkeypatch.setattr(settings, "ingest_uf", "ZZ")
    job = uuid.uuid4()
    try:
        assert health().status_code == 503
        with engine.begin() as c:
            c.execute(
                text(
                    "INSERT INTO ingestao_log(id,uf,data_inicial,data_final,status,finalizado_em) VALUES (:id,'ZZ','2025-01-01','2025-01-01','sucesso',now())"
                ),
                {"id": job},
            )
        assert health().status_code == 200
        with engine.begin() as c:
            c.execute(
                text(
                    "UPDATE ingestao_log SET finalizado_em=now()-interval '27 hours' WHERE id=:id"
                ),
                {"id": job},
            )
        assert health().status_code == 503
        with patch("app.ingestor.engine.connect", side_effect=RuntimeError("down")):
            assert health().status_code == 503
    finally:
        with engine.begin() as c:
            c.execute(text("DELETE FROM ingestao_log WHERE id=:id"), {"id": job})


@pytest.mark.asyncio
async def test_failed_status_cannot_report_healthy(monkeypatch):
    from app.main import app

    class Client:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def get(self, url):
            return httpx.Response(503, json={"healthy": True})

    # Isolate the Postgres listing: real integration covers its schema.
    class Rows:
        def mappings(self):
            return self

        def all(self):
            return []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, *args):
            return Rows()

    with (
        patch("app.main.httpx.AsyncClient", Client),
        patch("app.main.engine.connect", return_value=Connection()),
    ):
        response = TestClient(app).get("/api/ingestao/status")
    assert response.status_code == 200
    assert response.json()["ingestor"]["healthy"] is False


@pytest.mark.skipif(
    __import__("os").getenv("TEST_POSTGRES") != "1",
    reason="Requires migrated disposable Postgres",
)
@pytest.mark.asyncio
async def test_two_pages_finish_without_requesting_third(monkeypatch):
    job = uuid.uuid4()
    conn = engine.connect()
    calls = []
    test_lock = LOCK + 3
    monkeypatch.setattr(
        __import__("app.ingestion", fromlist=["LOCK"]), "LOCK", test_lock
    )
    conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": test_lock})
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO ingestao_log(id,uf,data_inicial,data_final,status) VALUES (:id,'ZZ','2025-01-01','2025-01-01','executando')"
            ),
            {"id": job},
        )
    # Keep one catalog code for this test without mutating the catalog.
    original_connect = engine.connect

    class Catalog:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def execute(self, *a):
            return self

        def scalars(self):
            return [6]

    async def pages(client, params):
        calls.append(params["pagina"])
        return {"data": [], "totalPaginas": 2}

    # Empty intermediate pages are invalid; use actual records for both pages.
    async def actual_pages(client, params):
        calls.append(params["pagina"])
        return {
            "data": [
                {
                    "numeroControlePNCP": str(job) + "-" + str(params["pagina"]),
                    "objetoCompra": "Teste",
                    "orgaoEntidade": {},
                    "unidadeOrgao": {"ufSigla": "ZZ"},
                    "modalidadeId": 6,
                    "dataPublicacaoPncp": "2025-01-01",
                }
            ],
            "totalPaginas": 2,
        }

    monkeypatch.setattr("app.ingestion.fetch_page", actual_pages)
    # Reflect table first so only the catalog SELECT requires the patched connect.
    from app.db import table

    table("licitacoes")
    first = True

    def catalog_then_real():
        nonlocal first
        if first:
            first = False
            return Catalog()
        return original_connect()

    try:
        with patch("app.ingestion.engine.connect", side_effect=catalog_then_real):
            await run_ingestion(job, "ZZ", date(2025, 1, 1), date(2025, 1, 1), conn)
        with engine.connect() as c:
            assert c.execute(
                text(
                    "SELECT status,registros_novos,paginas_processadas FROM ingestao_log WHERE id=:id"
                ),
                {"id": job},
            ).one() == ("sucesso", 2, 2)
        assert calls == [1, 2]
    finally:
        with engine.begin() as c:
            c.execute(
                text("DELETE FROM licitacoes WHERE numero_controle_pncp LIKE :k"),
                {"k": str(job) + "-%"},
            )
            c.execute(
                text("DELETE FROM ingestao_paginas WHERE job_id=:id"), {"id": job}
            )
            c.execute(text("DELETE FROM ingestao_log WHERE id=:id"), {"id": job})
