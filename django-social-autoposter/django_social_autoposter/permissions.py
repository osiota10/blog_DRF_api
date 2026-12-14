import secrets
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.permissions import BasePermission


class HasAutomationAPIKey(BasePermission):
    """
    Allows machine-to-machine requests carrying a valid X-API-Key header
    matching settings.N8N_AUTOMATION_API_KEY (using constant-time comparison).
    """

    def has_permission(self, request, view):
        expected_key = getattr(settings, "N8N_AUTOMATION_API_KEY", "") or ""
        provided_key = request.headers.get("X-API-Key", "") or ""
        if not expected_key or not provided_key:
            return False
        return secrets.compare_digest(provided_key, expected_key)


def get_request_or_admin_user(request):
    """
    Returns request.user when authenticated; otherwise falls back to the
    primary superuser/staff account for X-API-Key automation requests.
    """
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    UserModel = get_user_model()
    return (
        UserModel.objects.filter(is_superuser=True).order_by("id").first()
        or UserModel.objects.filter(is_staff=True).order_by("id").first()
        or UserModel.objects.order_by("id").first()
    )
