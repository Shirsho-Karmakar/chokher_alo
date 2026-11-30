"""Keep administration and storefront authentication independent per request."""

from copy import copy
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.sessions.exceptions import SessionInterrupted
from django.http import JsonResponse
from django.middleware.csrf import CsrfViewMiddleware
from django.shortcuts import redirect, resolve_url
from django.utils.cache import patch_cache_control


def uses_admin_session(request):
    path = request.path_info
    return path in {"/admin", "/admin-dashboard"} or path.startswith((
        "/admin/",
        "/admin-dashboard/",
        "/backend/retail/staff/",
        "/backend/api/wholesale/staff/",
    ))


def _with_cookie(request, standard_name, scoped_name):
    """Adapt Django's cookie lookup without changing shared settings or cookies."""
    scoped = copy(request)
    scoped.COOKIES = request.COOKIES.copy()
    scoped.COOKIES.pop(standard_name, None)
    if scoped_name in request.COOKIES:
        scoped.COOKIES[standard_name] = request.COOKIES[scoped_name]
    return scoped


def _rename_cookie(response, standard_name, scoped_name):
    if standard_name in response.cookies:
        cookie = response.cookies.pop(standard_name)
        cookie.set(scoped_name, cookie.value, cookie.coded_value)
        response.cookies[scoped_name] = cookie


def _authentication_required():
    response = JsonResponse({
        "ok": False,
        "error": {"code": "authentication_required", "message": "Sign in to continue."},
    }, status=401)
    patch_cache_control(response, private=True, no_store=True)
    return response


class IndependentSessionMiddleware(SessionMiddleware):
    def process_request(self, request):
        if not uses_admin_session(request):
            return super().process_request(request)
        scoped = _with_cookie(
            request, settings.SESSION_COOKIE_NAME, settings.ADMIN_SESSION_COOKIE_NAME,
        )
        super().process_request(scoped)
        request.session = scoped.session
        # SessionStore uses this for both the database expiry and cookie age.
        request.session.get_session_cookie_age = lambda: settings.ADMIN_SESSION_COOKIE_AGE

    def process_response(self, request, response):
        administration = uses_admin_session(request)
        scoped = _with_cookie(
            request, settings.SESSION_COOKIE_NAME, settings.ADMIN_SESSION_COOKIE_NAME,
        ) if administration else request
        try:
            response = super().process_response(scoped, response)
        except SessionInterrupted:
            # A concurrent logout/login deleted this request's old session.
            # Never recreate it or delete a newer cookie set by another tab.
            if request.path_info.startswith("/backend/"):
                return _authentication_required()
            login_url = "/admin/login/" if administration else "/login"
            response = redirect(login_url + "?" + urlencode({"next": request.get_full_path()}))
            patch_cache_control(response, private=True, no_store=True)
            return response
        if administration:
            _rename_cookie(response, settings.SESSION_COOKIE_NAME, settings.ADMIN_SESSION_COOKIE_NAME)
        return response


class IndependentCsrfViewMiddleware(CsrfViewMiddleware):
    def process_request(self, request):
        if uses_admin_session(request) and not settings.CSRF_USE_SESSIONS:
            # View-level @csrf_protect decorators must see the same secret as
            # this middleware, including Django's own admin login view.
            request.COOKIES = _with_cookie(
                request, settings.CSRF_COOKIE_NAME, settings.ADMIN_CSRF_COOKIE_NAME,
            ).COOKIES
        return super().process_request(request)

    def process_response(self, request, response):
        response = super().process_response(request, response)
        if uses_admin_session(request) and not settings.CSRF_USE_SESSIONS:
            # Also catches cookies emitted by view-level CSRF decorators.
            _rename_cookie(response, settings.CSRF_COOKIE_NAME, settings.ADMIN_CSRF_COOKIE_NAME)
        return response


class ApiAuthenticationMiddleware:
    """Return an actionable API error instead of following an HTML login page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            request.path_info.startswith("/backend/")
            and not request.user.is_authenticated
            and response.status_code in (301, 302)
            and urlsplit(response.get("Location", "")).path.rstrip("/")
            in {resolve_url(settings.LOGIN_URL).rstrip("/"), "/wholesale/login", "/admin/login"}
        ):
            response = _authentication_required()
        return response
