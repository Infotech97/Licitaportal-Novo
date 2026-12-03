import hmac
import uuid
from datetime import date

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.db import engine

app = FastAPI(title="Licitaportal — Etapa 1")


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(
        status_code=400,
        content={"detail": "Parâmetros inválidos; confira UF, datas e formatos"},
    )


@app.get("/health")
def health():
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/api/admin/ingestao", status_code=202)
async def ingest(
    uf: str,
    start: date | None = None,
    end: date | None = None,
    x_admin_token: str = Header(default=""),
):
    if not settings.admin_token or not settings.internal_token:
        raise HTTPException(503, "Ingestão manual não configurada")
    if not hmac.compare_digest(x_admin_token, settings.admin_token):
        raise HTTPException(401, "Token inválido")
    params = {"uf": uf}
    if start:
        params["start"] = start.isoformat()
    if end:
        params["end"] = end.isoformat()
    try:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            response = await client.post(
                settings.ingestor_url + "/internal/ingest",
                params=params,
                headers={"X-Internal-Token": settings.internal_token},
            )
        if response.status_code != 202:
            raise HTTPException(
                response.status_code,
                response.json().get("detail", "Ingestor recusou a solicitação"),
            )
        return response.json()
    except (httpx.RequestError, ValueError):
        raise HTTPException(
            503, "Ingestor indisponível; conclusão da solicitação não confirmada"
        )


@app.get("/api/ingestao/status")
async def status():
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            r = await client.get(settings.ingestor_url + "/health")
        health = r.json()
        if not isinstance(health, dict):
            raise ValueError("Resposta de saúde inválida")
        health["healthy"] = r.status_code == 200 and health.get("healthy") is True
    except (httpx.RequestError, ValueError):
        health = {"healthy": False, "erro": "Ingestor indisponível"}
    with engine.connect() as c:
        rows = (
            c.execute(
                text(
                    "SELECT DISTINCT ON (uf) uf,status,erro,iniciado_em,finalizado_em FROM ingestao_log ORDER BY uf,iniciado_em DESC"
                )
            )
            .mappings()
            .all()
        )
    return {"ingestor": health, "por_uf": [dict(r) for r in rows]}


@app.get("/api/ingestao/jobs/{job_id}")
def job(job_id: uuid.UUID):
    with engine.connect() as c:
        row = (
            c.execute(text("SELECT * FROM ingestao_log WHERE id=:id"), {"id": job_id})
            .mappings()
            .first()
        )
    if not row:
        raise HTTPException(404, "Job não encontrado")
    return dict(row)
