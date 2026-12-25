from datetime import datetime, timezone
import backend.invitation_email as mail


def configure(monkeypatch):
    for key,value in {'SMTP_HOST':'smtp.example.com','SMTP_USER':'test','SMTP_PASSWORD':'test','SMTP_FROM':'noreply@example.com','APP_PUBLIC_URL':'https://insightflow.example.com','SMTP_PORT':'587'}.items():
        monkeypatch.setenv(key,value)


def test_missing_sender_or_local_url_disables_delivery(monkeypatch):
    monkeypatch.delenv('INSIGHTFLOW_LOCAL_DB',raising=False)
    configure(monkeypatch)
    monkeypatch.delenv('SMTP_PASSWORD')
    assert not mail.email_delivery_available()
    monkeypatch.setenv('SMTP_PASSWORD','test')
    monkeypatch.setenv('APP_PUBLIC_URL','http://127.0.0.1:8018')
    assert not mail.email_delivery_available()


def test_notification_uses_tls_and_inbox_link(monkeypatch):
    configure(monkeypatch);events=[]
    class SMTP:
        def __init__(self,*args,**kwargs): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def starttls(self,**kwargs): events.append('tls')
        def login(self,*args): events.append('login')
        def send_message(self,message):
            events.append('send')
            assert message['To']=='recipient@example.com'
            assert 'https://insightflow.example.com/#/invitations' in message.get_content()
            assert 'accept the invitation' in message.get_content()
            return {}
    monkeypatch.setattr(mail.smtplib,'SMTP',SMTP)
    invitation={'email':'recipient@example.com','role':'reviewer','expires_at':datetime.now(timezone.utc)}
    assert mail.send_invitation_email(invitation,'Example project')=='sent'
    assert events==['tls','login','send']


def test_local_email_includes_code_without_localhost_link(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setenv('INSIGHTFLOW_LOCAL_DB','1')
    monkeypatch.delenv('APP_PUBLIC_URL')
    assert mail.email_delivery_available()
    body=mail._invitation_body({'role':'reviewer','verification_code':'example-code',
        'expires_at':datetime.now(timezone.utc)},'Demo')
    assert 'example-code' in body and 'http' not in body


def test_connection_failure_reports_failure_without_exposing_details(monkeypatch):
    configure(monkeypatch)
    def fail(*args,**kwargs): raise OSError('private provider error')
    monkeypatch.setattr(mail.smtplib,'SMTP',fail)
    invitation={'email':'recipient@example.com','role':'reviewer','expires_at':datetime.now(timezone.utc)}
    assert mail.send_invitation_email(invitation,'Example project')=='failed'
