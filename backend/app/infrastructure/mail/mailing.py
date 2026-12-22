import smtplib
import ssl
import uuid
from email.message import EmailMessage
from email.utils import formatdate

from app.core.settings import Settings
from app.utils.logger import get_logger

env_settings = Settings()
logger = get_logger(__name__)

EMAIL_DOMAIN = "@example.org"
CUSTOMER_ACCOUNT = "support@example.org"


def send_notification_mail(
    receivers: list[str],
    sender: str,
    subject: str,
    plain_message: str,
    html_message: str,
) -> None:
    """
    Sends a notification mail individually to all receivers.
    """
    if not env_settings.send_emails:
        logger.info("Sending emails is disabled for this environment, email sending aborted.")
        return
    if not sender.endswith(EMAIL_DOMAIN):
        logger.error("Cannot send email since incorrect sender mail address is configured.")
        return

    for receiver in receivers:
        message_id = "AR_" + uuid.uuid4().hex[:16]
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = receiver
        msg["Date"] = formatdate(localtime=True)
        msg.add_header("Message-ID", message_id)
        msg.set_content(plain_message)
        msg.add_alternative(
            html_message,
            subtype="html",
        )
        try:
            logger.info("Sending notification mail %s", message_id)
            session = smtplib.SMTP(env_settings.mail_relay, 25)
            session.ehlo()
            session.starttls(context=ssl.create_default_context())
            session.ehlo()
            session.login(CUSTOMER_ACCOUNT, env_settings.mail_password.get_secret_value())
            session.send_message(msg, sender, receiver)
            session.quit()
            logger.info("Successfully sent notification mail %s", message_id)
        except Exception:
            logger.exception("Failed to send notification mail %s", message_id)
