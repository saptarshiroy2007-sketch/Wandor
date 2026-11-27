"""
Notification service. WhatsApp is primary (that's what these institutes' parents/students
actually check), Twilio SMS is the fallback for when WhatsApp delivery fails or a number
isn't on WhatsApp.
"""
import httpx
from twilio.rest import Client as TwilioClient

from ..database import settings
import requests

def send_sms(to_phone: str, message: str) -> bool:
    """SMS via an Android phone running TextBee. Never raises: a failed SMS must not 500 an endpoint."""
    try:
        key = getattr(settings, "textbee_api_key", "")
        if not key:
            return False
        body = {"recipients": [sms_number(to_phone)], "message": message}
        device = getattr(settings, "textbee_device_id", "")
        if device:
            body["deviceId"] = device
        r = httpx.post("https://api.textbee.dev/api/v1/gateway/send-sms",
                       headers={"x-api-key": key}, json=body, timeout=10)
        return r.status_code in (200, 201, 202)
    except Exception:
        return False

def international_digits(phone: str) -> str:
    """Phones are STORED as bare digits (schemas.normalize_phone strips +91/91/0), so an Indian mobile is 10
    digits. WhatsApp Cloud API and Twilio both need the country code, or the send is rejected / goes to the
    wrong place. A bare 10-digit number gets DEFAULT_COUNTRY_CODE ("91"); any other length is assumed to
    already be a full international number and is left alone."""
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) == 10:
        return f"{settings.default_country_code}{digits}"
    return digits


def sms_number(phone: str) -> str:
    """Twilio wants E.164: '+' then country code then number."""
    return f"+{international_digits(phone)}"


def send_whatsapp(to_phone: str, message: str, template_name: str | None = None,
                  template_params: list[str] | None = None) -> bool:
    """
    Uses WhatsApp Cloud API directly (Meta). For anything outside the 24hr customer
    service window, you MUST use a pre-approved template (template_name) - free-form
    text only works if the user messaged you first within 24h. Class cancellation
    alerts should almost always go through an approved template for reliability.
    """
    url = f"https://graph.facebook.com/{settings.whatsapp_api_version}/{settings.whatsapp_phone_number_id}/messages"
    headers = {"Authorization": f"Bearer {settings.whatsapp_access_token}"}

    if template_name:
        template = {"name": template_name, "language": {"code": "en"}}
        if template_params:
            # Fills the template's {{1}}, {{2}}... body variables, in order. The template
            # must be created and approved in Meta Business Manager with exactly this many.
            template["components"] = [{
                "type": "body",
                "parameters": [{"type": "text", "text": str(v)} for v in template_params],
            }]
        payload = {
            "messaging_product": "whatsapp",
            "to": international_digits(to_phone),
            "type": "template",
            "template": template,
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "to": international_digits(to_phone),
            "type": "text",
            "text": {"body": message},
        }

    try:
        resp = httpx.post(url, json=payload, headers=headers, timeout=10)
        return resp.status_code == 200
    except httpx.HTTPError:
        return False




def notify(to_phone: str, message: str, template_name: str | None = None,
           template_params: list[str] | None = None) -> str:
    """Try WhatsApp first, fall back to SMS (which always carries the full `message`).
    Returns the channel that succeeded."""
    if send_whatsapp(to_phone, message, template_name, template_params):
        return "whatsapp"
    if send_sms(to_phone, message):
        return "sms"
    return "failed"
