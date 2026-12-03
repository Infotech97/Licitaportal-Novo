"""One digest per source/error across UFs, at most once per successful hour."""
import smtplib
import ssl
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy import text
from app.config import settings
from app.db import engine
from app.admin.alerts import ALERT_LOCK


def smtp_send(message):
    if not settings.smtp_host or not settings.smtp_from or not settings.smtp_to:
        raise ValueError('SMTP não configurado')
    if settings.smtp_tls == 'plain' and settings.smtp_user:
        raise ValueError('Credenciais SMTP exigem TLS')
    context = ssl.create_default_context()
    options = dict(host=settings.smtp_host, port=settings.smtp_port, timeout=10)
    client = smtplib.SMTP_SSL(**options, context=context) if settings.smtp_tls == 'ssl' else smtplib.SMTP(**options)
    with client:
        if settings.smtp_tls == 'starttls':
            client.ehlo()
            client.starttls(context=context)
            client.ehlo()
        if settings.smtp_user:
            client.login(settings.smtp_user, settings.smtp_password)
        refused = client.send_message(message)
        if refused:
            raise smtplib.SMTPRecipientsRefused(refused)


def send_group(alerts, send=None):
    message = EmailMessage()
    first = alerts[0]
    message['Subject'] = f"Licitaportal: {first['fonte']} / {first['erro_tipo']} ({len(alerts)} UFs)"
    message['From'] = settings.smtp_from
    message['To'] = settings.smtp_to
    message.set_content('Falhas definitivas de ingestão:\n' + '\n'.join(
        f"UF {a['uf']} | {a['severidade']} | {a['contagem']} ocorrências | alerta {a['id']}" for a in alerts))
    (send or smtp_send)(message)


def notify_pending(*, now=None, send=None):
    now = now or datetime.now(timezone.utc)
    sent = 0
    # Transaction lock reserves all groups across concurrent processes. SMTP is bounded.
    with engine.begin() as c:
        c.execute(text('SELECT pg_advisory_xact_lock(:k)'), {'k': ALERT_LOCK})
        alerts = c.execute(text('''SELECT * FROM alertas_admin WHERE estado='aberto'
            AND severidade IN ('warning','critical') AND status_notificacao IN ('pendente','falha_envio')
            ORDER BY fonte,erro_tipo,uf''')).mappings().all()
        groups = {}
        for a in alerts:
            groups.setdefault((a['fonte'], a['erro_tipo']), []).append(a)
        for (source, kind), group in groups.items():
            c.execute(text('''INSERT INTO notificacao_grupos(fonte,erro_tipo) VALUES (:s,:k)
                ON CONFLICT DO NOTHING'''), {'s': source, 'k': kind})
            last = c.execute(text('SELECT ultimo_envio_em FROM notificacao_grupos WHERE fonte=:s AND erro_tipo=:k'), {'s': source, 'k': kind}).scalar()
            if last is not None and now - last < timedelta(hours=1):
                continue
            status, error = 'notificado', None
            try:
                send_group(group, send=send)
            except Exception as exc:
                # Never persist SMTP exception text: servers may echo credentials/addresses.
                status, error = 'falha_envio', type(exc).__name__
            for a in group:
                c.execute(text('''UPDATE alertas_admin SET status_notificacao=:status,
                    tentativas_envio=tentativas_envio+1,ultima_tentativa_em=:now,erro_envio=:error,
                    ultimo_envio_em=CASE WHEN :status='notificado' THEN :now ELSE ultimo_envio_em END
                    WHERE id=:id'''), dict(id=a['id'], status=status, now=now, error=error))
                c.execute(text('''INSERT INTO acoes_admin(id,operacao,ator,alerta_id,resultado)
                    VALUES (:id,'notificar_email','sistema',:alert,:status)'''),
                    dict(id=uuid.uuid4(), alert=a['id'], status=status))
            if status == 'notificado':
                c.execute(text('UPDATE notificacao_grupos SET ultimo_envio_em=:now WHERE fonte=:s AND erro_tipo=:k'), {'now': now, 's': source, 'k': kind})
                sent += 1
    return sent


if __name__ == '__main__':
    print({'grupos_enviados': notify_pending()})
