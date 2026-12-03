from unittest.mock import Mock


def test_three_ufs_send_one_grouped_email():
    from app.admin.notifications import send_group
    alerts = [dict(id=str(i), uf=uf, fonte='PNCP', erro_tipo='rate_limit', severidade='warning', contagem=1) for i, uf in enumerate(['AM', 'AC', 'PA'])]
    send = Mock()
    send_group(alerts, send=send)
    send.assert_called_once()
    body = send.call_args.args[0].get_content()
    assert all(uf in body for uf in ['AM', 'AC', 'PA'])


def test_smtp_local_sink(monkeypatch):
    import importlib.util
    from pathlib import Path
    from threading import Thread
    from app.config import settings
    from app.admin.notifications import send_group
    path = Path(__file__).parent / 'fixtures/smtp_stub.py'
    spec = importlib.util.spec_from_file_location('smtp_stub', path)
    stub = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stub)
    with stub.Server(('127.0.0.1', 0)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        monkeypatch.setattr(settings, 'smtp_host', '127.0.0.1')
        monkeypatch.setattr(settings, 'smtp_port', server.server_address[1])
        monkeypatch.setattr(settings, 'smtp_tls', 'plain')
        monkeypatch.setattr(settings, 'smtp_user', '')
        monkeypatch.setattr(settings, 'smtp_from', 'sender@example.test')
        monkeypatch.setattr(settings, 'smtp_to', 'admin@example.test')
        try:
            send_group([dict(id='test', fonte='PNCP', erro_tipo='rate_limit', uf='AM', severidade='warning', contagem=1)])
            assert len(server.messages) == 1
            assert b'UF AM' in server.messages[0]
        finally:
            server.shutdown()
            thread.join(timeout=2)


def test_starttls_required_and_certificate_verification(monkeypatch):
    import ssl
    from app.config import settings
    from app.admin.notifications import smtp_send
    from email.message import EmailMessage
    monkeypatch.setattr(settings, 'smtp_host', 'smtp.example.test')
    monkeypatch.setattr(settings, 'smtp_from', 'sender@example.test')
    monkeypatch.setattr(settings, 'smtp_to', 'admin@example.test')
    monkeypatch.setattr(settings, 'smtp_tls', 'starttls')
    monkeypatch.setattr(settings, 'smtp_user', 'user')
    monkeypatch.setattr(settings, 'smtp_password', 'secret')
    smtp = Mock()
    smtp.__enter__ = Mock(return_value=smtp)
    smtp.__exit__ = Mock(return_value=False)
    smtp.send_message.return_value = {}
    monkeypatch.setattr('app.admin.notifications.smtplib.SMTP', Mock(return_value=smtp))
    smtp_send(EmailMessage())
    context = smtp.starttls.call_args.kwargs['context']
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname
    smtp.login.assert_called_once_with('user', 'secret')
