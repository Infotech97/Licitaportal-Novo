import os
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from app.db import engine

pytestmark = pytest.mark.skipif(os.getenv('TEST_POSTGRES') != '1', reason='Requires migrated disposable Postgres')


@pytest.fixture
def db():
    with engine.begin() as c:
        c.execute(text('TRUNCATE ingestao_tarefas, alertas_admin, alertas_tarefas, acoes_admin, notificacao_grupos CASCADE'))
    jobs = []
    yield jobs
    with engine.begin() as c:
        c.execute(text('TRUNCATE ingestao_tarefas, alertas_admin, alertas_tarefas, acoes_admin, notificacao_grupos CASCADE'))
        for job in jobs:
            c.execute(text('DELETE FROM ingestao_log WHERE id=:id'), {'id': job})


def failed_task(jobs, uf='AM', state='erro', kind='rate_limit', job=None):
    from app.tasks import PageTrace
    if job is None:
        job = uuid.uuid4()
        jobs.append(job)
        with engine.begin() as c:
            c.execute(text("INSERT INTO ingestao_log(id,uf,data_inicial,data_final,status) VALUES (:id,:uf,'2025-01-01','2025-01-01','erro')"), {'id': job, 'uf': uf})
    task = PageTrace(job, uf, 6, 1, {'pagina': 1}, 'https://pncp.gov.br/api/test')
    task.finish(state, kind)
    return job, task.id


def test_detect_idempotent_aggregate_and_ignore_retry(db):
    from app.admin.alerts import detect_alerts
    job, _ = failed_task(db)
    assert detect_alerts(job) == 1
    assert detect_alerts(job) == 0
    job2, _ = failed_task(db)
    assert detect_alerts(job2) == 1
    recovered, _ = failed_task(db, state='retry')
    assert detect_alerts(recovered) == 0
    with engine.connect() as c:
        assert c.execute(text('SELECT contagem,severidade FROM alertas_admin')).one() == (2, 'warning')
        assert c.execute(text('SELECT count(*) FROM alertas_tarefas')).scalar() == 2


def test_smtp_down_records_failure_then_recovers(db):
    from app.admin.alerts import detect_alerts
    from app.admin.notifications import notify_pending
    job, _ = failed_task(db)
    detect_alerts(job)
    down = Mock(side_effect=ConnectionRefusedError('secret must not be stored'))
    assert notify_pending(send=down) == 0
    with engine.connect() as c:
        assert c.execute(text('SELECT status_notificacao,tentativas_envio,ultimo_envio_em,erro_envio FROM alertas_admin')).one() == ('falha_envio', 1, None, 'ConnectionRefusedError')
    send = Mock()
    assert notify_pending(send=send) == 1
    assert notify_pending(send=send) == 0
    send.assert_called_once()
    with engine.connect() as c:
        assert c.execute(text('SELECT status_notificacao,tentativas_envio FROM alertas_admin')).one() == ('notificado', 2)
        assert c.execute(text("SELECT count(*) FROM acoes_admin WHERE resultado='falha_envio'")).scalar() == 1


def test_cross_uf_digest_hour_boundary_and_concurrency(db):
    from app.admin.alerts import detect_alerts
    from app.admin.notifications import notify_pending
    for uf in ['AM', 'AC', 'PA']:
        job, _ = failed_task(db, uf=uf)
        detect_alerts(job)
    send = Mock()
    now = datetime.now(timezone.utc)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: notify_pending(now=now, send=send), range(2)))
    assert sorted(results) == [0, 1]
    send.assert_called_once()
    assert all(uf in send.call_args.args[0].get_content() for uf in ['AM', 'AC', 'PA'])
    job, _ = failed_task(db, uf='AP')
    detect_alerts(job)
    assert notify_pending(now=now + timedelta(seconds=3599), send=send) == 0
    assert notify_pending(now=now + timedelta(seconds=3600), send=send) == 1
    assert send.call_count == 2


def test_info_alert_not_notified(db):
    from app.admin.alerts import detect_alerts
    from app.admin.notifications import notify_pending
    job, _ = failed_task(db)
    detect_alerts(job)
    with engine.begin() as c:
        c.execute(text("UPDATE alertas_admin SET severidade='info'"))
    send = Mock()
    assert notify_pending(send=send) == 0
    send.assert_not_called()
