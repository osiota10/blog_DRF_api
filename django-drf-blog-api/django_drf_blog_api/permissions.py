import secrets
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.permissions import BasePermission


def _resolve_key_via_autoposter(provided_key: str):
    """Delegates to django_social_autoposter user-bound AutomationAPIKey lookup when installed."""
    try:
        from django_social_autoposter.authentication import resolve_automation_api_key
        return resolve_automation_api_key(provided_key)
    except Exception:
        return None, None


class HasAutomationAPIKey(BasePermission):
    """
    Allows machine-to-machine requests carrying a valid X-API-Key header.
    Resolves user-bound AutomationAPIKey records (via django_social_autoposter) first
    so request.user is attributed to the key owner, then falls back to
    settings.N8N_AUTOMATION_API_KEY using constant-time comparison.
    """

    def has_permission(self, request, view):
        provided_key = request.headers.get("X-API-Key", "") or ""
        if not provided_key:
            return False

        user, auth_obj = _resolve_key_via_autoposter(provided_key)
        if user:
            if not getattr(getattr(request, "user", None), "is_authenticated", False):
                request.user = user
                request._auth = auth_obj
            return True

        expected_key = getattr(settings, "N8N_AUTOMATION_API_KEY", "") or ""
        if not expected_key:
            return False
        return secrets.compare_digest(provided_key, expected_key)


def get_request_or_admin_user(request):
    """
    Returns request.user when authenticated; otherwise resolves X-API-Key user
    or falls back to the primary superuser/staff account.
    """
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user

    provided_key = request.headers.get("X-API-Key", "") or ""
    if provided_key:
        key_user, _ = _resolve_key_via_autoposter(provided_key)
        if key_user:
            return key_user

    UserModel = get_user_model()
    return (
        UserModel.objects.filter(is_superuser=True).order_by("id").first()
        or UserModel.objects.filter(is_staff=True).order_by("id").first()
        or UserModel.objects.order_by("id").first()
    )
