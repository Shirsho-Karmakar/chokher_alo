from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.cache import patch_cache_control

from apps.wholesale.permissions import has_approved_wholesale_access

from .session_middleware import uses_admin_session


class AccountModeIsolationMiddleware:
    """Strictly isolate retail and wholesale authenticated sessions."""

    WHOLESALE_PREFIXES = (
        "/wholesale/",
        "/api/wholesale/",
    )

    RETAIL_PREFIXES = (
        "/catalogue/",
        "/prescriptions/",
        "/lenses/",
        "/cart/",
        "/retail/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    @staticmethod
    def _blocked(message):
        response = JsonResponse(
            {
                "ok": False,
                "error": {
                    "code": "account_mode_mismatch",
                    "message": message,
                },
            },
            status=403,
        )
        patch_cache_control(response, private=True, no_store=True)
        return response

    def __call__(self, request):
        user = getattr(request, "user", None)

        if (
            not user
            or not getattr(user, "is_authenticated", False)
            or getattr(user, "is_staff", False)
            or getattr(user, "is_superuser", False)
            or uses_admin_session(request)
        ):
            return self.get_response(request)

        mode = request.session.get("account_mode", "retail")
        pending_wholesale = mode == "wholesale" and not has_approved_wholesale_access(user)
        if not request.path_info.startswith("/backend/"):
            if pending_wholesale and request.path_info.rstrip('/') != '/wholesale/dashboard' and not request.path_info.startswith(('/static/', '/products/', '/fonts/')):
                response = redirect('/wholesale/dashboard')
                patch_cache_control(response, private=True, no_store=True)
                return response
            return self.get_response(request)
        path = request.path_info[len("/backend"):]

        if mode == "wholesale":
            if path.startswith(self.RETAIL_PREFIXES):
                return self._blocked(
                    "This wholesale session cannot access the retail store. "
                    "Sign out, then sign in through Retail."
                )
            if pending_wholesale and path != '/wholesale/status/' and not path.startswith(('/auth/', '/wholesale/auth/')):
                response = JsonResponse({
                    'ok': False,
                    'error': {'code': 'wholesale_verification_required', 'message': 'Call 7001613061 to verify your registered number for wholesale access.'},
                }, status=403)
                patch_cache_control(response, private=True, no_store=True)
                return response

        elif mode == "retail":
            if path.startswith(self.WHOLESALE_PREFIXES):
                return self._blocked(
                    "This retail session cannot access the wholesale store. "
                    "Sign out, then sign in through Wholesale."
                )

        else:
            request.session["account_mode"] = "retail"
            request.session.modified = True

        response = self.get_response(request)
        if mode == 'wholesale':
            patch_cache_control(response, private=True, no_store=True)
        return response
