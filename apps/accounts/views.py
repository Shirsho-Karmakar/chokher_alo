import hashlib
import secrets

from django.conf import settings
from django.contrib.auth import login, logout
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.clickjacking import xframe_options_sameorigin

from apps.accounts.authentication import (
    PhoneAccountAlreadyExists,
    PhoneAccountNotFound,
    PublicPhoneLoginNotAllowed,
    get_or_create_phone_user,
)
from apps.accounts.models import PhoneEmailVerificationReceipt, PhoneOTPChallenge
from apps.accounts.phone_email import (
    InvalidPhoneEmailVerification,
    PhoneEmailUnavailable,
    validated_result_url,
    verified_phone_number,
)
from apps.accounts.otp.exceptions import (
    InvalidPhoneNumber,
    OTPAlreadyUsed,
    OTPDeliveryError,
    OTPExpired,
    OTPInvalidCode,
    OTPNotReady,
    OTPResendTooSoon,
    OTPSendLimitExceeded,
    OTPTooManyAttempts,
)
from apps.accounts.otp.services import (
    issue_phone_otp,
    verify_phone_otp,
)
from apps.wholesale.models import WholesaleAccount


DJANGO_MODEL_BACKEND = (
    "django.contrib.auth.backends.ModelBackend"
)


def _error_response(
    *,
    code: str,
    message: str,
    status: int,
    **extra,
) -> JsonResponse:
    payload = {
        "ok": False,
        "error": {
            "code": code,
            "message": message,
        },
    }

    payload["error"].update(extra)

    return JsonResponse(payload, status=status)


def _request_otp(request, *, purpose: str) -> JsonResponse:
    try:
        challenge = issue_phone_otp(
            phone_number=request.POST.get("phone_number"),
            purpose=purpose,
        )
    except InvalidPhoneNumber as exc:
        return _error_response(
            code="invalid_phone_number",
            message=str(exc),
            status=400,
        )
    except OTPResendTooSoon as exc:
        return _error_response(
            code="otp_resend_too_soon",
            message=str(exc),
            status=429,
            retry_after_seconds=exc.retry_after_seconds,
        )
    except OTPSendLimitExceeded as exc:
        return _error_response(
            code="otp_send_limit_exceeded",
            message=str(exc),
            status=429,
        )
    except OTPDeliveryError:
        return _error_response(
            code="otp_delivery_failed",
            message=(
                "The OTP could not be sent. "
                "Please try again later."
            ),
            status=503,
        )

    response_data = {
    "ok": True,
    "challenge_id": str(challenge.id),
    "expires_in_seconds": settings.PHONE_OTP_TTL_SECONDS,
    "resend_after_seconds": settings.PHONE_OTP_RESEND_SECONDS,
    "delivery_channel": "whatsapp" if challenge.provider_name == "meta_whatsapp" else "sms",
    }

    development_otp = getattr(
        challenge,
        "development_otp",
        None,
    )

    # Never expose OTPs in production.
    if settings.DEBUG and development_otp:
        response_data["development_otp"] = development_otp

    return JsonResponse(
        response_data,
        status=201,
    )


def _verify_otp(
    request,
    *,
    purpose: str,
    create_wholesale_account: bool,
) -> JsonResponse:
    auth_action = "auto" if create_wholesale_account else request.POST.get("auth_action", "auto")
    if auth_action not in {"auto", "signup", "login"}:
        return _error_response(code="invalid_auth_action", message="Choose Sign in or Log in.", status=400)
    customer_name = ""
    if not create_wholesale_account and auth_action != "login":
        customer_name = " ".join(request.POST.get("full_name", "").split())
        if not customer_name or len(customer_name) > 150:
            return _error_response(
                code="invalid_name",
                message="Enter your full name (up to 150 characters).",
                status=400,
            )

    try:
        challenge = verify_phone_otp(
            challenge_id=request.POST.get("challenge_id"),
            code=request.POST.get("code", ""),
            expected_purpose=purpose,
        )
    except OTPInvalidCode as exc:
        extra = {}

        if exc.remaining_attempts is not None:
            extra["remaining_attempts"] = exc.remaining_attempts

        return _error_response(
            code="invalid_otp",
            message="The OTP is invalid.",
            status=400,
            **extra,
        )
    except OTPExpired:
        return _error_response(
            code="otp_expired",
            message="The OTP has expired.",
            status=410,
        )
    except OTPAlreadyUsed:
        return _error_response(
            code="otp_already_used",
            message="This OTP has already been used.",
            status=409,
        )
    except OTPTooManyAttempts:
        return _error_response(
            code="otp_attempt_limit_exceeded",
            message=(
                "Too many incorrect attempts. "
                "Request a new OTP."
            ),
            status=429,
        )
    except OTPNotReady:
        return _error_response(
            code="otp_not_ready",
            message="The OTP is not ready for verification.",
            status=409,
        )

    return _complete_phone_login(
        request, phone_number=challenge.phone_number,
        create_wholesale_account=create_wholesale_account, customer_name=customer_name,
        auth_action=auth_action,
    )


def _complete_phone_login(request, *, phone_number, create_wholesale_account, customer_name="", auth_action="auto"):
    try:
        user, user_created = get_or_create_phone_user(phone_number=phone_number, auth_action=auth_action)
    except PhoneAccountAlreadyExists as exc:
        return _error_response(code="account_exists", message=str(exc), status=409)
    except PhoneAccountNotFound as exc:
        return _error_response(code="account_not_found", message=str(exc), status=404)
    except PublicPhoneLoginNotAllowed as exc:
        return _error_response(
            code="phone_login_not_allowed",
            message=str(exc),
            status=403,
        )

    if not create_wholesale_account and auth_action != "login":
        first_name, _, last_name = customer_name.partition(" ")
        user.first_name = first_name
        user.last_name = last_name
        user.save(update_fields=["first_name", "last_name"])

    login(
        request,
        user,
        backend=DJANGO_MODEL_BACKEND,
    )

    # This browser session is explicitly retail OR wholesale.
    # The customer must sign out before entering the other portal.
    request.session["account_mode"] = (
        "wholesale"
        if create_wholesale_account
        else "retail"
    )
    request.session.modified = True

    response_data = {
        "ok": True,
        "user_created": user_created,
        "phone_number": user.phone_number,
    }

    if not create_wholesale_account:
        response_data["redirect_url"] = "/"
        return JsonResponse(response_data)

    wholesale_account, wholesale_created = (
        WholesaleAccount.objects.get_or_create(user=user)
    )

    if wholesale_account.is_approved:
        redirect_url = reverse("wholesale:dashboard")
    else:
        redirect_url = reverse("wholesale:status")

    response_data.update(
        {
            "redirect_url": redirect_url,
            "wholesale": {
                "created": wholesale_created,
                "reference_id": wholesale_account.reference_id,
                "status": wholesale_account.status,
            },
        }
    )

    return JsonResponse(response_data)


@require_GET
@never_cache
def phone_login_config(request):
    return JsonResponse({"ok": True, "phone_email_enabled": bool(settings.PHONE_EMAIL_CLIENT_ID)})


def _phone_email_attempt(request, *, wholesale, token):
    purpose = "wholesale" if wholesale else "retail"
    attempt = request.session.get("phone_email_attempts", {}).get(purpose, {})
    if (
        not isinstance(token, str) or not token
        or not constant_time_compare(token, attempt.get("token", ""))
        or attempt.get("expires_at", 0) <= timezone.now().timestamp()
    ):
        return None
    return attempt


@require_POST
@never_cache
def start_phone_email(request, wholesale=False):
    if not settings.PHONE_EMAIL_CLIENT_ID:
        return _error_response(code="phone_email_disabled", message="Phone login is unavailable.", status=503)
    auth_action = "auto" if wholesale else request.POST.get("auth_action", "auto")
    if auth_action not in {"auto", "signup", "login"}:
        return _error_response(code="invalid_auth_action", message="Choose Sign in or Log in.", status=400)
    # Starting sign-in explicitly ends any previous customer identity. A saved
    # website session must not stand in for this new verification attempt.
    if request.user.is_authenticated:
        logout(request)
    purpose = "wholesale" if wholesale else "retail"
    attempts = request.session.get("phone_email_attempts", {})
    token = secrets.token_urlsafe(32)
    attempts[purpose] = {
        "token": token,
        "auth_action": auth_action,
        "expires_at": timezone.now().timestamp() + settings.PHONE_EMAIL_LOGIN_TTL_SECONDS,
    }
    request.session["phone_email_attempts"] = attempts
    response = JsonResponse({
        "ok": True, "attempt_token": token,
        "widget_url": reverse("accounts:phone_email_widget") + "?mode=" + purpose + "&attempt=" + token,
    })
    # This is the legacy Phone.Email cookie on OUR domain. Provider-domain SSO
    # cookies can only be reset by Phone.Email itself.
    response.delete_cookie("ph_email_jwt")
    return response


@require_GET
@never_cache
@xframe_options_sameorigin
def phone_email_widget(request):
    attempt = _phone_email_attempt(
        request, wholesale=request.GET.get("mode") == "wholesale", token=request.GET.get("attempt"),
    )
    if not settings.PHONE_EMAIL_CLIENT_ID or not attempt:
        return _error_response(code="phone_email_expired", message="Restart phone verification.", status=400)
    # The provider script registers global DOM and message handlers. An isolated
    # document disposes of them when React unmounts/navigates to another portal.
    return render(request, "accounts/phone_email_widget.html", {
        "client_id": settings.PHONE_EMAIL_CLIENT_ID,
        "button_label": "Log in with phone" if attempt.get("auth_action") == "login" else "Sign in with phone",
    })


@require_POST
@never_cache
def verify_phone_email(request, wholesale=False):
    if not settings.PHONE_EMAIL_CLIENT_ID:
        return _error_response(code="phone_email_disabled", message="Phone login is unavailable.", status=503)
    attempt = _phone_email_attempt(request, wholesale=wholesale, token=request.POST.get("attempt_token"))
    if not attempt:
        return _error_response(code="phone_email_expired", message="Restart phone verification.", status=400)
    auth_action = attempt.get("auth_action", "auto")
    customer_name = " ".join(request.POST.get("full_name", "").split())
    if not wholesale and auth_action != "login" and (not customer_name or len(customer_name) > 150):
        return _error_response(code="invalid_name", message="Enter your full name (up to 150 characters).", status=400)
    try:
        result_url = validated_result_url(request.POST.get("user_json_url"))
        digest = hashlib.sha256(result_url.encode("utf-8")).hexdigest()
        if PhoneEmailVerificationReceipt.objects.filter(pk=digest).exists():
            return _error_response(code="phone_email_used", message="Verify your phone again to sign in.", status=409)
        phone_number = verified_phone_number(result_url)
    except InvalidPhoneEmailVerification:
        return _error_response(code="phone_email_invalid", message="Phone verification was invalid. Please try again.", status=400)
    except PhoneEmailUnavailable:
        return _error_response(code="phone_email_unavailable", message="Phone verification could not be checked. Please try again.", status=502)

    try:
        with transaction.atomic():
            # The unique digest also rejects concurrent attempts in other
            # sessions/workers. Never persist the verification URL itself.
            PhoneEmailVerificationReceipt.objects.create(result_digest=digest)
            response = _complete_phone_login(
                request, phone_number=phone_number, create_wholesale_account=wholesale,
                customer_name=customer_name,
                auth_action=auth_action,
            )
    except IntegrityError:
        return _error_response(code="phone_email_used", message="Verify your phone again to sign in.", status=409)
    attempts = request.session.get("phone_email_attempts", {})
    attempts.pop("wholesale" if wholesale else "retail", None)
    request.session["phone_email_attempts"] = attempts
    return response


@require_POST
def request_retail_phone_otp(request):
    return _request_otp(
        request,
        purpose=PhoneOTPChallenge.Purpose.RETAIL_LOGIN,
    )


@require_POST
def verify_retail_phone_otp(request):
    return _verify_otp(
        request,
        purpose=PhoneOTPChallenge.Purpose.RETAIL_LOGIN,
        create_wholesale_account=False,
    )


@require_POST
def request_wholesale_phone_otp(request):
    return _request_otp(
        request,
        purpose=PhoneOTPChallenge.Purpose.WHOLESALE_LOGIN,
    )


@require_POST
def verify_wholesale_phone_otp(request):
    return _verify_otp(
        request,
        purpose=PhoneOTPChallenge.Purpose.WHOLESALE_LOGIN,
        create_wholesale_account=True,
    )


@require_GET
@ensure_csrf_cookie
def csrf_cookie(request):
    return JsonResponse({"ok": True})


@require_GET
@never_cache
@ensure_csrf_cookie
def session_status(request):
    user = request.user
    if not getattr(user, "is_authenticated", False):
        return JsonResponse({"ok": True, "authenticated": False, "account_mode": None, "user": None, "wholesale": None})

    wholesale = None
    try:
        account = user.wholesale_account
    except WholesaleAccount.DoesNotExist:
        account = None

    if account is not None:
        wholesale = {
            "reference_id": account.reference_id,
            "status": account.status,
            "status_label": account.get_status_display(),
            "is_approved": account.is_approved,
        }

    account_mode = request.session.get(
        "account_mode",
        "retail",
    )

    return JsonResponse({
        "ok": True,
        "authenticated": True,
        "account_mode": account_mode,
        "user": {
            "id": user.pk,
            "phone_number": user.phone_number,
            "phone_verified": bool(user.phone_verified),
            "email": user.email or None,
            "first_name": user.first_name,
            "last_name": user.last_name,
        },
        "wholesale": wholesale,
    })


@require_POST
def logout_view(request):
    logout(request)
    response = JsonResponse({"ok": True})
    response.delete_cookie("ph_email_jwt")
    return response
