"""Fetch the verified identity for Phone.Email's user_json_url widget flow."""
import json
import re
from dataclasses import dataclass
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings

from .otp.exceptions import InvalidPhoneNumber
from .otp.phone import normalize_indian_phone_number


class InvalidPhoneEmailVerification(Exception):
    pass


class PhoneEmailUnavailable(Exception):
    pass


@dataclass(frozen=True)
class PhoneEmailIdentity:
    phone_number: str
    first_name: str = ""
    last_name: str = ""

    @property
    def full_name(self):
        return " ".join(part for part in (self.first_name, self.last_name) if part)


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validated_result_url(value):
    # A browser supplies this bearer URL. Only fetch the provider's documented
    # JSON path; never follow redirects or accept arbitrary hosts/credentials.
    if not isinstance(value, str) or len(value) > 512:
        raise InvalidPhoneEmailVerification
    try:
        parsed = urlsplit(value)
        valid = (
            parsed.scheme == "https"
            and parsed.netloc == "user.phone.email"
            and not parsed.query and not parsed.fragment
            and re.fullmatch(r"/user_[A-Za-z0-9_-]+\.json", parsed.path)
        )
    except ValueError:
        valid = False
    if not valid or any(ord(char) <= 32 for char in value):
        raise InvalidPhoneEmailVerification
    return value


def verified_identity(result_url):
    result_url = validated_result_url(result_url)
    request = Request(result_url, headers={"Accept": "application/json"})
    try:
        with build_opener(_NoRedirects()).open(
            request, timeout=settings.PHONE_EMAIL_TIMEOUT_SECONDS,
        ) as response:
            if response.status != 200:
                raise PhoneEmailUnavailable
            raw = response.read(16385)
    except HTTPError as exc:
        status = exc.code
        exc.close()
        if 300 <= status < 500 and status != 429:
            raise InvalidPhoneEmailVerification from None
        raise PhoneEmailUnavailable from None
    except (URLError, OSError, TimeoutError, HTTPException):
        raise PhoneEmailUnavailable from None

    try:
        if len(raw) > 16384:
            raise ValueError
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError
        # Some integrations include the client ID. Reject a mismatch whenever
        # supplied; the documented widget payload only guarantees phone fields.
        if "client_id" in payload and str(payload["client_id"]) != settings.PHONE_EMAIL_CLIENT_ID:
            raise ValueError
        country = payload["user_country_code"]
        number = payload["user_phone_number"]
        if country not in ("+91", "91") or not isinstance(number, str):
            raise ValueError
        if not re.fullmatch(r"[6-9][0-9]{9}", number):
            raise ValueError
        names = []
        for field in ("user_first_name", "user_last_name"):
            value = payload.get(field, "")
            if value is None:
                value = ""
            if not isinstance(value, str):
                raise ValueError
            names.append(" ".join(value.split()))
        full_name = " ".join(part for part in names if part)
        if len(full_name) > 150 or any(ord(character) < 32 for character in full_name):
            raise ValueError
        return PhoneEmailIdentity(
            phone_number=normalize_indian_phone_number("+91" + number),
            first_name=names[0], last_name=names[1],
        )
    except (ValueError, TypeError, KeyError, InvalidPhoneNumber):
        raise InvalidPhoneEmailVerification from None


def verified_phone_number(result_url):
    return verified_identity(result_url).phone_number
