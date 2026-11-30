"""Meta WhatsApp Cloud API transport and authentication-template provider."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from ..phone import normalize_indian_phone_number
from .base import BaseOTPProvider, OTPDeliveryResult


class WhatsAppDeliveryError(Exception):
    """Safe error text: never include tokens, OTPs, or provider response bodies."""


def _required(name):
    value = str(getattr(settings, name, "") or "").strip()
    if not value:
        raise ImproperlyConfigured(f"{name} is required for WhatsApp delivery.")
    return value


def send_template(*, phone_number, template_name, components, language=None):
    token = _required("WHATSAPP_ACCESS_TOKEN")
    sender = _required("WHATSAPP_PHONE_NUMBER_ID")
    version = _required("WHATSAPP_API_VERSION")
    if not sender.isascii() or not sender.isdigit():
        raise ImproperlyConfigured("WHATSAPP_PHONE_NUMBER_ID must be the numeric Meta phone-number ID.")
    if not re.fullmatch(r"v\d+\.\d+", version):
        raise ImproperlyConfigured("WHATSAPP_API_VERSION must have a version such as v27.0.")
    if not re.fullmatch(r"[a-z0-9_]+", template_name):
        raise ImproperlyConfigured("Use the exact approved WhatsApp template name.")
    recipient = normalize_indian_phone_number(phone_number).lstrip("+")
    payload = {
        "messaging_product": "whatsapp", "recipient_type": "individual", "to": recipient,
        "type": "template", "template": {
            "name": template_name, "language": {"code": language or settings.WHATSAPP_TEMPLATE_LANGUAGE},
            "components": components,
        },
    }
    request = Request(
        f"https://graph.facebook.com/{version}/{sender}/messages",
        data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=settings.WHATSAPP_TIMEOUT_SECONDS) as response:
            raw = response.read()
    except HTTPError as exc:
        exc.close()
        raise WhatsAppDeliveryError(f"WhatsApp rejected delivery (HTTP {exc.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise WhatsAppDeliveryError("WhatsApp could not be reached. Please try again.") from None
    try:
        result = json.loads(raw)
        message = result["messages"][0]
        message_id = message["id"]
        rejected = "error" in result or message.get("message_status") in {"failed", "rejected"}
        if rejected or not isinstance(message_id, str) or not message_id.strip():
            raise ValueError
    except (ValueError, TypeError, KeyError, IndexError):
        raise WhatsAppDeliveryError("WhatsApp did not confirm message acceptance.") from None
    return message_id


class MetaWhatsAppOTPProvider(BaseOTPProvider):
    provider_name = "meta_whatsapp"

    def send(self, *, phone_number, code, purpose):
        # The server-generated code is the source of truth for both login modes.
        template = _required("WHATSAPP_OTP_TEMPLATE_NAME")
        if not re.fullmatch(r"[0-9]{4,15}", code):
            raise ValueError("WhatsApp OTP must contain 4–15 digits.")
        parameters = [{"type": "text", "text": code}]
        message_id = send_template(phone_number=phone_number, template_name=template, components=[
            {"type": "body", "parameters": parameters},
            {"type": "button", "sub_type": "url", "index": "0", "parameters": parameters},
        ])
        return OTPDeliveryResult(message_id=message_id)
