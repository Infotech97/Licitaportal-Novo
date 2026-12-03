"""Detection is idempotent per definitive failed attempt."""
import uuid
from sqlalchemy import text
from app.db import engine

# Shared with notification reservation: prevents lost occurrence updates during SMTP.
ALERT_LOCK = 74201950


def detect_alerts(job_id):
    with engine.begin() as c:
        c.execute(text('SELECT pg_advisory_xact_lock(:k)'), {'k': ALERT_LOCK})
        tasks = c.execute(text('''SELECT t.* FROM ingestao_tarefas t
            JOIN ingestao_log j ON j.id=t.job_id
            LEFT JOIN alertas_tarefas a ON a.tarefa_id=t.id
            WHERE t.job_id=:job AND t.estado='erro' AND a.tarefa_id IS NULL
            AND j.status IN ('erro','sucesso') ORDER BY t.iniciado_em,t.id'''), {'job': job_id}).mappings().all()
        for t in tasks:
            kind = t['erro_tipo'] or 'interno'
            severity = 'warning' if kind in ('rate_limit', 'timeout', 'rede') else 'critical'
            alert = c.execute(text('''INSERT INTO alertas_admin
                (id,tarefa_id,fonte,uf,erro_tipo,severidade)
                VALUES (:id,:task,:source,:uf,:kind,:severity)
                ON CONFLICT(fonte,uf,erro_tipo) DO UPDATE SET
                tarefa_id=EXCLUDED.tarefa_id,ultima_ocorrencia=now(),contagem=alertas_admin.contagem+1,
                estado='aberto',status_notificacao='pendente'
                RETURNING id'''), dict(id=uuid.uuid4(), task=t['id'], source=t['fonte'], uf=t['uf'], kind=kind, severity=severity)).scalar_one()
            c.execute(text('INSERT INTO alertas_tarefas VALUES (:task,:alert)'), {'task': t['id'], 'alert': alert})
            c.execute(text('''INSERT INTO acoes_admin(id,operacao,ator,tarefa_id,alerta_id,resultado)
                VALUES (:id,'detectar_alerta','sistema',:task,:alert,'criado_ou_agregado')'''),
                dict(id=uuid.uuid4(), task=t['id'], alert=alert))
        return len(tasks)
