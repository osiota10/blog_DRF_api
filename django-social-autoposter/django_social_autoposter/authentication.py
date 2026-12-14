import secrets
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


def _get_fallback_admin_user():
    UserModel = get_user_model()
    return (
        UserModel.objects.filter(is_superuser=True, is_active=True).order_by("id").first()
        or UserModel.objects.filter(is_staff=True, is_active=True).order_by("id").first()
        or UserModel.objects.filter(is_active=True).order_by("id").first()
    )


def resolve_automation_api_key(provided_key: str):
    """
    Validates an X-API-Key value against:
      1. Active user-bound AutomationAPIKey records in the database.
      2. settings.N8N_AUTOMATION_API_KEY (mapped to primary superuser/staff account).

    Returns (user, auth_object) if valid, else (None, None).
    """
    if not provided_key:
        return None, None

    # 1. Database user-bound API key
    try:
        from .models import AutomationAPIKey
        key_hash = AutomationAPIKey.hash_key(provided_key)
        api_key = (
            AutomationAPIKey.objects.select_related("user")
            .filter(key_hash=key_hash, is_active=True)
            .first()
        )
        if api_key and api_key.verify_key(provided_key) and api_key.user and api_key.user.is_active:
            AutomationAPIKey.objects.filter(pk=api_key.pk).update(last_used_at=timezone.now())
            return api_key.user, api_key
    except Exception:
        pass

    # 2. Backward-compatible environment variable key
    expected_env_key = getattr(settings, "N8N_AUTOMATION_API_KEY", "") or ""
    if expected_env_key and secrets.compare_digest(provided_key, expected_env_key):
        fallback_user = _get_fallback_admin_user()
        if fallback_user:
            return fallback_user, "env_automation_key"

    return None, None


class AutomationAPIKeyAuthentication(BaseAuthentication):
    """
    DRF authentication backend that resolves X-API-Key to the owning user account.
    Returns None when X-API-Key is absent so JWT / Session auth proceeds untouched.
    """

    def authenticate(self, request):
        provided_key = request.headers.get("X-API-Key", "") or ""
        if not provided_key:
            return None

        user, auth_obj = resolve_automation_api_key(provided_key)
        if not user:
            raise AuthenticationFailed("Invalid or inactive X-API-Key.")
        return (user, auth_obj)

    def authenticate_header(self, request):
        return "X-API-Key"
