import asyncio
import hmac
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.db import engine
from app.ingestion import LOCK, run_ingestion
from app.tasks import reconcile_interrupted

UFS = set(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()
)
tasks = set()
logging.basicConfig(level=logging.INFO, format="%(message)s")


def accept_job(uf: str, start: date, end: date) -> dict[str, str]:
    connection = engine.connect()
    if not connection.execute(
        text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK}
    ).scalar():
        connection.close()
        raise HTTPException(409, "Já existe uma ingestão em execução")
    job = uuid.uuid4()
    try:
        with engine.begin() as c:
            # A held global lock proves no previous ingest worker is still active.
            c.execute(
                text(
                    "UPDATE ingestao_log SET status='interrompida',erro='Execução anterior interrompida',finalizado_em=now() WHERE status='executando'"
                )
            )
            reconcile_interrupted(c)
            c.execute(
                text(
                    "INSERT INTO ingestao_log(id,uf,data_inicial,data_final,status) VALUES (:id,:uf,:start,:end,'executando')"
                ),
                dict(id=job, uf=uf, start=start, end=end),
            )
        task = asyncio.create_task(run_ingestion(job, uf, start, end, connection))
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return {"job_id": str(job), "status_url": f"/api/ingestao/jobs/{job}"}
    except BaseException:
        try:
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK})
        finally:
            connection.close()
        raise


@asynccontextmanager
async def lifespan(app):
    scheduler = AsyncIOScheduler(timezone=settings.ingest_timezone)
    if settings.scheduler_enabled:

        async def daily():
            from zoneinfo import ZoneInfo

            now = datetime.now(ZoneInfo(settings.ingest_timezone))
            start = (now - timedelta(hours=48)).date()
            try:
                accept_job(settings.ingest_uf, start, now.date())
            except HTTPException:
                pass

        scheduler.add_job(
            daily,
            "cron",
            hour=settings.ingest_hour,
            minute=0,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
    # Reconcile stale jobs only after acquiring the global lock.
    with engine.connect() as c:
        if c.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK}).scalar():
            try:
                with engine.begin() as w:
                    w.execute(
                        text(
                            "UPDATE ingestao_log SET status='interrompida',erro='Processo reiniciado',finalizado_em=now() WHERE status='executando'"
                        )
                    )
                    reconcile_interrupted(w)
            finally:
                c.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK})
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)
    for task in list(tasks):
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="Licitaportal ingestor", lifespan=lifespan)
from fastapi.exceptions import RequestValidationError


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        status_code=400, content={"detail": "Parâmetros inválidos; confira UF e datas"}
    )


@app.post("/internal/ingest", status_code=202)
async def ingest(
    uf: str,
    start: date | None = None,
    end: date | None = None,
    x_internal_token: str = Header(default=""),
):
    if not settings.internal_token:
        raise HTTPException(503, "Token interno não configurado")
    if not hmac.compare_digest(x_internal_token, settings.internal_token):
        raise HTTPException(401, "Token inválido")
    if uf not in UFS:
        raise HTTPException(400, "UF inválida")
    if uf != settings.ingest_uf:
        raise HTTPException(400, "Etapa 1 habilitada somente para a UF configurada")
    end = end or datetime.now(ZoneInfo(settings.ingest_timezone)).date()
    start = start or end - timedelta(days=2)
    if start > end:
        raise HTTPException(400, "Datas invertidas")
    return accept_job(uf, start, end)


@app.get("/health")
def health():
    try:
        with engine.connect() as c:
            last = c.execute(
                text(
                    "SELECT max(finalizado_em) FROM ingestao_log WHERE status='sucesso' AND uf=:uf"
                ),
                {"uf": settings.ingest_uf},
            ).scalar()
            running = c.execute(
                text(
                    "SELECT count(*) FROM ingestao_log WHERE status='executando' AND uf=:uf"
                ),
                {"uf": settings.ingest_uf},
            ).scalar()
        healthy = last is not None and datetime.now(timezone.utc) - last < timedelta(
            hours=26
        )
        return JSONResponse(
            status_code=200 if healthy else 503,
            content={
                "healthy": healthy,
                "ultima_atualizacao": last.isoformat() if last else None,
                "executando": running,
                "uf": settings.ingest_uf,
            },
        )
    except Exception:
        return JSONResponse(
            status_code=503, content={"healthy": False, "erro": "Banco indisponível"}
        )
