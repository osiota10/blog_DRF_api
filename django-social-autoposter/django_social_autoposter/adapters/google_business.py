import logging
import requests
from .base import BaseSocialAdapter

logger = logging.getLogger(__name__)


class GoogleBusinessAdapter(BaseSocialAdapter):
    platform_name = "google_business"

    def _resolve_location_path(self) -> str:
        """
        Resolves the Google Business Profile parent resource path:
        'accounts/{account_id}/locations/{location_id}'.
        """
        raw = str(self.creds.get('page_or_account_id') or '').strip().strip('/')
        extra_data = self.creds.get('extra_data') or {}
        account_id = str(extra_data.get('account_id') or '').strip().strip('/')

        if not raw:
            return ''
        if raw.startswith('accounts/') and '/locations/' in raw:
            return raw
        if raw.startswith('locations/') and account_id:
            acc = account_id if account_id.startswith('accounts/') else f"accounts/{account_id}"
            return f"{acc}/{raw}"
        if account_id:
            acc = account_id if account_id.startswith('accounts/') else f"accounts/{account_id}"
            return f"{acc}/locations/{raw}"
        return ''

    def _refresh_access_token(self) -> str:
        """
        Exchanges OAuth 2.0 refresh_token + client_id + client_secret for a fresh access_token.
        Persists the refreshed token to SocialPlatformConfig if present.
        """
        refresh_token = self.creds.get('refresh_token')
        client_id = self.creds.get('api_key') or self.creds.get('client_id')
        client_secret = self.creds.get('api_secret') or self.creds.get('client_secret')

        if not (refresh_token and client_id and client_secret):
            return ''

        try:
            res = requests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    'client_id': client_id,
                    'client_secret': client_secret,
                    'refresh_token': refresh_token,
                    'grant_type': 'refresh_token',
                },
                timeout=20,
            )
            data = res.json() if getattr(res, 'content', None) else {}
            new_token = data.get('access_token')
            if res.status_code == 200 and new_token:
                self.creds['access_token'] = new_token
                try:
                    from ..models import SocialPlatformConfig
                    SocialPlatformConfig.objects.filter(platform=self.platform_name).update(access_token=new_token)
                except Exception:
                    pass
                return new_token
            logger.warning("Google Business OAuth token refresh failed (%s): %s", res.status_code, data)
        except Exception as e:
            logger.warning("Google Business OAuth token refresh exception: %s", e)
        return ''

    def publish(self, broadcast) -> dict:
        location_path = self._resolve_location_path()
        access_token = self.creds.get('access_token') or ''
        extra_data = self.creds.get('extra_data') or {}

        if not location_path:
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': (
                    'Missing Google Business Profile location path. Set page_or_account_id to '
                    '"accounts/<account_id>/locations/<location_id>" (or set location_id with extra_data.account_id).'
                ),
                'raw_response': None,
            }

        if not access_token:
            access_token = self._refresh_access_token()

        if not access_token:
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': (
                    'Missing Google Business Profile OAuth 2.0 Access Token (or Refresh Token + Client ID + Client Secret).'
                ),
                'raw_response': None,
            }

        # Build summary (up to 1500 chars). If link_url is set, attach as callToAction instead of duplicating raw URL.
        parts = []
        if broadcast.title:
            parts.append(broadcast.title)
        if broadcast.message:
            parts.append(broadcast.message)
        summary = "\n\n".join(filter(None, parts))
        if len(summary) > 1500:
            summary = summary[:1497].rstrip() + "..."

        payload = {
            "languageCode": extra_data.get('language_code', 'en-US'),
            "topicType": extra_data.get('topic_type', 'STANDARD'),
            "summary": summary or "New Update",
        }

        if broadcast.link_url:
            payload["callToAction"] = {
                "actionType": extra_data.get('action_type', 'LEARN_MORE'),
                "url": broadcast.link_url,
            }

        media_list = self.get_media_list(broadcast)
        if media_list:
            b_extra = getattr(broadcast, 'extra_data', None) or {}
            payload["media"] = [
                {
                    "mediaFormat": (
                        "VIDEO"
                        if self.is_video_url(u, b_extra if len(media_list) == 1 else None)
                        else "PHOTO"
                    ),
                    "sourceUrl": u,
                }
                for u in media_list[:10]
            ]

        endpoint = f"https://mybusiness.googleapis.com/v4/{location_path}/localPosts"

        try:
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            }
            res = requests.post(endpoint, json=payload, headers=headers, timeout=30)

            # Auto-refresh once on 401 Unauthorized if refresh credentials exist
            if res.status_code == 401:
                refreshed = self._refresh_access_token()
                if refreshed:
                    headers["Authorization"] = f"Bearer {refreshed}"
                    res = requests.post(endpoint, json=payload, headers=headers, timeout=30)

            data = res.json() if getattr(res, 'content', None) else {}
            if res.status_code in (200, 201) and 'name' in data:
                post_name = str(data['name'])
                return {
                    'success': True,
                    'post_id': post_name,
                    'post_url': data.get('searchUrl') or "https://business.google.com",
                    'error': None,
                    'raw_response': data,
                }

            err_obj = data.get('error', {}) if isinstance(data, dict) else {}
            err_msg = err_obj.get('message') if isinstance(err_obj, dict) else str(data)
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': f"Google Business Profile API error ({res.status_code}): {err_msg or data}",
                'raw_response': data,
            }
        except Exception as e:
            logger.exception("Error executing Google Business Profile broadcast")
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': str(e),
                'raw_response': None,
            }
