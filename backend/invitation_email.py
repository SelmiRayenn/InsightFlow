"""Project invitation notifications. Membership still requires verified acceptance."""
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit

try:
    import mailtrap as mt
except ImportError:  # SMTP remains available when the optional API client is not installed.
    mt = None


def email_delivery_available():
    if _mailtrap_configured():
        return True
    required = ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'SMTP_FROM')
    if not all(os.environ.get(key, '').strip() for key in required):
        return False
    try:
        return ((_public_url_available() or os.getenv('INSIGHTFLOW_LOCAL_DB')=='1')
                and int(os.environ.get('SMTP_PORT', '587')) in (465, 587))
    except ValueError:
        return False


def _public_url_available():
    try:
        url = urlsplit(os.environ['APP_PUBLIC_URL'])
        return (url.scheme == 'https' and bool(url.hostname)
                and url.hostname not in ('localhost', '127.0.0.1', '::1')
                and not url.username and not url.password and not url.query and not url.fragment)
    except (KeyError, ValueError):
        return False


def _mailtrap_configured():
    return bool(mt and os.environ.get('MAILTRAP_TOKEN', '').strip()
                and os.environ.get('MAILTRAP_FROM_EMAIL', '').strip()
                and _public_url_available())


def _invitation_body(invitation, project_name):
    if invitation.get('verification_code'):
        instructions = ('This project runs on a local computer. Open InsightFlow on that computer, '
                        'sign in with this email address and go to Invitations > Received.\n'
                        f'Enter this one-time invitation code: {invitation["verification_code"]}\n'
                        'Do not share this code.\n\n')
    else:
        url = os.environ['APP_PUBLIC_URL'].rstrip('/') + '/#/invitations'
        instructions = f'Open {url}\n\n'
    role = {'moderator': 'Moderator', 'data_scientist': 'Data Scientist', 'reviewer': 'Reviewer'}[invitation['role']]
    return (
        f'You have been invited to join "{project_name}" in InsightFlow as a {role}.\n\n'
        f'{instructions}'
        'Sign in or register using this email address, then accept the invitation. '
        'Opening this link does not grant access automatically.\n\n'
        f'The invitation expires on {invitation["expires_at"].isoformat()}.\n'
        'If you do not recognize this invitation, you can ignore it.\n'
    )


def _send_with_mailtrap(invitation, project_name):
    message = mt.Mail(
        sender=mt.Address(
            email=os.environ['MAILTRAP_FROM_EMAIL'],
            name=os.environ.get('MAILTRAP_FROM_NAME', 'InsightFlow'),
        ),
        to=[mt.Address(email=invitation['email'])],
        subject='Your InsightFlow project invitation',
        text=_invitation_body(invitation, project_name),
        category='Project invitation',
    )
    mt.MailtrapClient(token=os.environ['MAILTRAP_TOKEN']).send(message)


def send_invitation_email(invitation, project_name):
    if not email_delivery_available():
        return 'not_configured'
    try:
        if _mailtrap_configured():
            _send_with_mailtrap(invitation, project_name)
            return 'sent'
        message = EmailMessage()
        message['From'] = os.environ['SMTP_FROM']
        message['To'] = invitation['email']
        message['Subject'] = 'Your InsightFlow project invitation'
        message.set_content(_invitation_body(invitation, project_name))
        port = int(os.environ.get('SMTP_PORT', '587'))
        context = ssl.create_default_context()
        if port == 465:
            client = smtplib.SMTP_SSL(os.environ['SMTP_HOST'], port, timeout=8, context=context)
        else:
            client = smtplib.SMTP(os.environ['SMTP_HOST'], port, timeout=8)
        with client:
            if port == 587:
                client.starttls(context=context)
            password = os.environ['SMTP_PASSWORD']
            if os.environ['SMTP_HOST'].lower() == 'smtp.gmail.com':
                password = password.replace(' ', '')
            client.login(os.environ['SMTP_USER'], password)
            refused = client.send_message(message)
        return 'failed' if refused else 'sent'
    except (OSError, smtplib.SMTPException, ValueError, KeyError):
        # Never expose credentials or SMTP responses to the client.
        return 'failed'
