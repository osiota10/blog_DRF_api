import logging
import os
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone
from django.conf import settings
from django.core.files.storage import default_storage
from django.utils import timezone
from django.utils.dateparse import parse_datetime

logger = logging.getLogger(__name__)

TEMP_SOCIAL_FOLDER = getattr(settings, "SOCIAL_TEMP_MEDIA_FOLDER", "social_broadcast_tmp/")
TEMP_SOCIAL_TAG = "social_temp_media"
TEMP_MAX_AGE_HOURS = getattr(settings, "SOCIAL_TEMP_MEDIA_MAX_AGE_HOURS", 2)


def _has_cloudinary() -> bool:
    try:
        import cloudinary
        cfg = cloudinary.config()
        return bool(cfg.cloud_name and cfg.api_key and cfg.api_secret)
    except Exception:
        return False


def upload_temp_media(uploaded_file, request=None) -> dict:
    """
    Uploads a file to temporary storage (Cloudinary if configured, else Django default_storage)
    and returns {'url', 'public_id', 'resource_type', 'format', 'bytes', 'name', 'temporary'}.
    """
    if _has_cloudinary():
        import cloudinary.uploader
        res = cloudinary.uploader.upload(
            uploaded_file,
            folder=TEMP_SOCIAL_FOLDER,
            resource_type="auto",
            tags=[TEMP_SOCIAL_TAG],
        )
        return {
            "url": res.get("secure_url", res.get("url")),
            "public_id": res.get("public_id"),
            "resource_type": res.get("resource_type", "image"),
            "format": res.get("format"),
            "bytes": res.get("bytes"),
            "name": getattr(uploaded_file, "name", "media"),
            "temporary": True,
        }

    # Fallback: local MEDIA_ROOT/social_tmp/
    ext = os.path.splitext(getattr(uploaded_file, "name", ""))[1] or ".bin"
    rel_path = f"social_tmp/{uuid.uuid4().hex}{ext}"
    saved_path = default_storage.save(rel_path, uploaded_file)
    file_url = default_storage.url(saved_path)
    if request and file_url.startswith("/"):
        file_url = request.build_absolute_uri(file_url)

    return {
        "url": file_url,
        "public_id": saved_path,
        "resource_type": "video" if ext.lower() in (".mp4", ".mov", ".m4v", ".webm") else "image",
        "format": ext.lstrip("."),
        "bytes": getattr(uploaded_file, "size", None),
        "name": getattr(uploaded_file, "name", "media"),
        "temporary": True,
    }


def delete_temp_media(public_id: str, resource_type: str = "image") -> dict:
    """Deletes a temporary media asset from Cloudinary or Django default_storage."""
    if _has_cloudinary():
        import cloudinary.uploader
        return cloudinary.uploader.destroy(public_id, resource_type=resource_type, invalidate=True)

    if default_storage.exists(public_id):
        default_storage.delete(public_id)
        return {"result": "ok"}
    return {"result": "not_found"}


def cleanup_expired_temp_media():
    """
    Purges temporary uploads older than TEMP_MAX_AGE_HOURS that are not
    referenced by any pending/scheduled/publishing SocialBroadcast.
    """
    try:
        from .models import SocialBroadcast
        active = SocialBroadcast.objects.filter(
            status__in=["scheduled", "publishing", "pending"]
        ).only("image_url", "media_urls")
        protected_urls = set()
        for b in active:
            if b.image_url:
                protected_urls.add(b.image_url)
            if isinstance(b.media_urls, list):
                protected_urls.update(u for u in b.media_urls if u)

        cutoff = timezone.now() - timedelta(hours=TEMP_MAX_AGE_HOURS)

        if _has_cloudinary():
            import cloudinary.api
            import cloudinary.uploader
            for res_type in ("image", "video"):
                try:
                    result = cloudinary.api.resources_by_tag(
                        TEMP_SOCIAL_TAG,
                        resource_type=res_type,
                        max_results=100,
                    )
                except Exception:
                    continue
                for item in result.get("resources", []):
                    public_id = item.get("public_id")
                    secure_url = item.get("secure_url") or item.get("url")
                    created_dt = parse_datetime(item.get("created_at", ""))
                    if not public_id or (secure_url and secure_url in protected_urls):
                        continue
                    if created_dt and created_dt > cutoff:
                        continue
                    try:
                        cloudinary.uploader.destroy(public_id, resource_type=res_type, invalidate=True)
                    except Exception as err:
                        logger.warning("Failed purging %s: %s", public_id, err)
        else:
            # Local default_storage cleanup in social_tmp/
            try:
                _, files = default_storage.listdir("social_tmp")
            except Exception:
                files = []
            for fname in files:
                rel_path = f"social_tmp/{fname}"
                try:
                    file_url = default_storage.url(rel_path)
                    if any(file_url in u or rel_path in u for u in protected_urls):
                        continue
                    created_dt = default_storage.get_created_time(rel_path)
                    if timezone.is_naive(created_dt):
                        created_dt = created_dt.replace(tzinfo=dt_timezone.utc)
                    if created_dt <= cutoff:
                        default_storage.delete(rel_path)
                except Exception as err:
                    logger.warning("Failed purging local temp media %s: %s", rel_path, err)
    except Exception as exc:
        logger.warning("Temp media cleanup failed: %s", exc)
