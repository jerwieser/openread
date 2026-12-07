"""Send mail through Azure Communication Services.

Locally the console backend is used instead, so confirmation links show up in
the logs.
"""

import logging

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)


class AzureCommunicationEmailBackend(BaseEmailBackend):
    def __init__(self, *args, **kwargs):
        self.fail_silently = kwargs.pop("fail_silently", False)
        super().__init__(*args, **kwargs)

    def send_messages(self, email_messages):
        if not email_messages:
            return 0
        from azure.communication.email import EmailClient

        client = EmailClient.from_connection_string(settings.AZURE_COMMUNICATION_CONNECTION_STRING)
        sent = 0
        for message in email_messages:
            plain = message.body or ""
            html = next((content for content, mime in message.alternatives if mime == "text/html"), None)
            payload = {
                "senderAddress": settings.DEFAULT_FROM_EMAIL,
                "recipients": {"to": [{"address": address} for address in message.to]},
                "content": {"subject": message.subject, "plainText": plain},
            }
            if html:
                payload["content"]["html"] = html
            try:
                client.begin_send(payload).result()
            except Exception:
                if not self.fail_silently:
                    raise
                logger.exception("Could not send email %r", message.subject)
            else:
                sent += 1
        return sent
