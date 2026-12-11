"""Gmail SMTP 郵件寄送模組。"""

from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 465


def send_gmail(
    sender_email: str,
    app_password: str,
    recipients: list[str],
    subject: str,
    html_body: str,
    plain_body: str,
) -> None:
    """透過 Gmail SMTP (SSL) 寄送 multipart HTML 郵件。"""
    if not sender_email or not app_password:
        raise ValueError("缺少 GMAIL_ADDRESS 或 GMAIL_APP_PASSWORD 環境變數，無法寄信。")

    to_list = [addr.strip() for addr in recipients if addr.strip()]
    if not to_list:
        to_list = [sender_email]

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender_email
    msg["To"] = ", ".join(to_list)

    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT, timeout=30) as server:
        server.login(sender_email, app_password)
        server.sendmail(sender_email, to_list, msg.as_string())

    logger.info("郵件寄送成功 -> %s（主旨：%s）", ", ".join(to_list), subject)
