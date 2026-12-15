import requests
import logging
import os
import time
import mimetypes
from .base import BaseSocialAdapter

logger = logging.getLogger(__name__)


class LinkedInAdapter(BaseSocialAdapter):
    platform_name = "linkedin"
    supports_comments = True

    def _fetch_image_bytes(self, image_source: str):
        if not image_source:
            return None
        image_source = str(image_source).strip()

        # 1. Full HTTP/HTTPS URL
        if image_source.startswith(('http://', 'https://')):
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept": "*/*"
                }
                res = requests.get(image_source, headers=headers, timeout=60)
                if res.status_code == 200:
                    return res.content
                logger.warning(f"Failed to fetch image from URL {image_source} ({res.status_code})")
            except Exception as e:
                logger.warning(f"Exception downloading image {image_source}: {e}")
            return None

        # 2. Local filesystem path
        if os.path.exists(image_source):
            try:
                with open(image_source, 'rb') as f:
                    return f.read()
            except Exception as e:
                logger.warning(f"Exception reading local image file {image_source}: {e}")
            return None

        # 3. Relative to Django MEDIA_ROOT if available
        try:
            from django.conf import settings
            media_root = getattr(settings, 'MEDIA_ROOT', None)
            if media_root:
                clean_rel = image_source.lstrip('/')
                media_url = getattr(settings, 'MEDIA_URL', '/media/').strip('/')
                if clean_rel.startswith(media_url):
                    clean_rel = clean_rel[len(media_url):].lstrip('/')
                full_path = os.path.join(media_root, clean_rel)
                if os.path.exists(full_path):
                    with open(full_path, 'rb') as f:
                        return f.read()
        except Exception as e:
            logger.warning(f"Exception reading media file relative to MEDIA_ROOT: {e}")

        return None

    def _upload_image(self, author_urn: str, access_token: str, image_bytes: bytes, filename: str = None) -> str:
        """Backward-compatible helper for uploading an image asset to LinkedIn."""
        return self._upload_asset(
            author_urn=author_urn,
            access_token=access_token,
            media_bytes=image_bytes,
            filename=filename,
            recipe="urn:li:digitalmediaRecipe:feedshare-image"
        )

    def _upload_asset(
        self,
        author_urn: str,
        access_token: str,
        media_bytes: bytes,
        filename: str = None,
        recipe: str = "urn:li:digitalmediaRecipe:feedshare-image",
    ) -> str:
        """
        Registers an upload with LinkedIn Assets API, uploads raw media bytes via PUT,
        verifies that the Digital Media Asset transitions to AVAILABLE, and returns the asset URN.
        """
        register_url = "https://api.linkedin.com/v2/assets?action=registerUpload"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json"
        }
        payload = {
            "registerUploadRequest": {
                "recipes": [recipe],
                "owner": author_urn,
                "serviceRelationships": [
                    {
                        "relationshipType": "OWNER",
                        "identifier": "urn:li:userGeneratedContent"
                    }
                ],
                "supportedUploadMechanism": ["SYNCHRONOUS_UPLOAD"]
            }
        }

        try:
            reg_res = requests.post(register_url, json=payload, headers=headers, timeout=20)
            if reg_res.status_code not in [200, 201]:
                logger.warning(f"LinkedIn image registerUpload failed ({reg_res.status_code}): {reg_res.text}")
                return None

            data = reg_res.json() if reg_res.content else {}
            val = data.get('value', {})
            asset_urn = val.get('asset')
            upload_mechanism = val.get('uploadMechanism', {})
            media_upload_http = upload_mechanism.get('com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest', {})
            upload_url = media_upload_http.get('uploadUrl')

            if not upload_url or not asset_urn:
                logger.warning(f"LinkedIn registerUpload response missing uploadUrl or asset: {data}")
                return None

            upload_headers = dict(media_upload_http.get('headers') or {})
            if 'Authorization' not in upload_headers:
                upload_headers['Authorization'] = f"Bearer {access_token}"

            # Detect content-type if possible
            content_type = None
            if filename:
                clean_filename = str(filename).split('?', 1)[0].split('#', 1)[0]
                content_type, _ = mimetypes.guess_type(clean_filename)
            if not content_type:
                if media_bytes.startswith(b'\x89PNG'):
                    content_type = 'image/png'
                elif media_bytes.startswith(b'\xff\xd8'):
                    content_type = 'image/jpeg'
                elif media_bytes.startswith(b'GIF8'):
                    content_type = 'image/gif'
                elif media_bytes.startswith(b'RIFF') and b'WEBP' in media_bytes[:16]:
                    content_type = 'image/webp'
                elif "feedshare-video" in recipe:
                    content_type = 'video/mp4'
                else:
                    content_type = 'application/octet-stream'
            elif "feedshare-video" in recipe and content_type == 'application/octet-stream':
                content_type = 'video/mp4'

            if 'Content-Type' not in upload_headers:
                upload_headers['Content-Type'] = content_type

            upload_res = requests.put(upload_url, data=media_bytes, headers=upload_headers, timeout=120)
            if upload_res.status_code not in [200, 201]:
                logger.warning(f"LinkedIn media binary upload failed ({upload_res.status_code}): {upload_res.text}")
                return None

            # Verify asset status is AVAILABLE
            asset_id = asset_urn.split(":")[-1]
            status_url = f"https://api.linkedin.com/v2/assets/{asset_id}"

            is_video_recipe = "feedshare-video" in recipe
            max_polls = 20 if is_video_recipe else 5
            poll_sleep = 3.0 if is_video_recipe else 0.5

            for _ in range(max_polls):
                check_res = requests.get(status_url, headers=headers, timeout=15)
                if check_res.status_code == 200:
                    try:
                        asset_info = check_res.json() if callable(getattr(check_res, 'json', None)) else {}
                    except Exception:
                        asset_info = {}
                    recipes = asset_info.get("recipes", [])
                    if any(r.get("status") == "AVAILABLE" for r in recipes):
                        return asset_urn
                    if any(r.get("status") == "CLIENT_ERROR" for r in recipes):
                        logger.warning(f"LinkedIn asset {asset_urn} failed processing: {asset_info}")
                        return None
                time.sleep(poll_sleep)

            if is_video_recipe:
                logger.warning(f"LinkedIn video asset {asset_urn} did not become AVAILABLE within {max_polls * poll_sleep}s.")
                return None
            return asset_urn
        except Exception as e:
            logger.exception(f"Error during LinkedIn image upload: {e}")
            return None

    def publish(self, broadcast) -> dict:
        org_or_person_id = self.creds.get('page_or_account_id')
        access_token = self.creds.get('access_token')

        if not org_or_person_id or not access_token:
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': 'Missing LinkedIn Organization/Person ID or Access Token in configuration / .env',
                'raw_response': None
            }

        url = "https://api.linkedin.com/v2/ugcPosts"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json"
        }

        # Resolve author URN
        if str(org_or_person_id).startswith("urn:li:"):
            author_urn = str(org_or_person_id)
        elif str(org_or_person_id).isdigit():
            author_urn = f"urn:li:organization:{org_or_person_id}"
        else:
            author_urn = f"urn:li:person:{org_or_person_id}"

        commentary_parts = []
        if broadcast.title:
            commentary_parts.append(broadcast.title)
        if broadcast.message:
            commentary_parts.append(broadcast.message)

        # 1. Attempt to upload media assets (images or video) if image_url or media_urls provided
        extra_data = getattr(broadcast, 'extra_data', None) or {}
        media_list = self.get_media_list(broadcast)
        video_sources = [src for src in media_list if self.is_video_url(src, extra_data if len(media_list) == 1 else None)]
        has_video = bool(video_sources)

        asset_urns = []
        share_category = "VIDEO" if has_video else "IMAGE"
        target_sources = video_sources[:1] if has_video else media_list
        recipe = "urn:li:digitalmediaRecipe:feedshare-video" if has_video else "urn:li:digitalmediaRecipe:feedshare-image"

        for media_src in target_sources:
            media_bytes = self._fetch_image_bytes(media_src)
            if media_bytes:
                urn = self._upload_asset(author_urn, access_token, media_bytes, filename=str(media_src), recipe=recipe)
                if urn:
                    asset_urns.append(urn)
            else:
                logger.warning(f"Could not retrieve media bytes from URL/path: {media_src}")

        # 2. Abort if media was explicitly provided but all uploads failed
        if target_sources and not asset_urns:
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': 'LinkedIn media upload failed; post aborted instead of publishing without media.',
                'raw_response': None
            }

        # 3. Build share_content based on uploaded assets or link
        use_comment_cta = self.should_put_link_in_comment(broadcast)
        if asset_urns:
            if use_comment_cta:
                commentary_parts.append(self.LINK_IN_COMMENT_CTA)
            elif broadcast.link_url:
                commentary_parts.append(broadcast.link_url)
            commentary = "\n\n".join(filter(None, commentary_parts)) or "New Update"

            default_label = "Post Video" if has_video else "Post Image"
            media_items = [
                {
                    "status": "READY",
                    "media": urn,
                    "title": {
                        "text": f"{broadcast.title or default_label} ({idx + 1})" if len(asset_urns) > 1 else (broadcast.title or default_label)
                    }
                }
                for idx, urn in enumerate(asset_urns)
            ]

            share_content = {
                "shareCommentary": {"text": commentary},
                "shareMediaCategory": share_category,
                "media": media_items
            }
        elif broadcast.link_url and not use_comment_cta:
            commentary = "\n\n".join(filter(None, commentary_parts)) or "New Update"
            share_content = {
                "shareCommentary": {"text": commentary},
                "shareMediaCategory": "ARTICLE",
                "media": [{
                    "status": "READY",
                    "originalUrl": broadcast.link_url,
                    "title": {"text": broadcast.title or "Read More"}
                }]
            }
        else:
            if use_comment_cta:
                commentary_parts.append(self.LINK_IN_COMMENT_CTA)
            commentary = "\n\n".join(filter(None, commentary_parts)) or "New Update"
            share_content = {
                "shareCommentary": {"text": commentary},
                "shareMediaCategory": "NONE"
            }

        payload = {
            "author": author_urn,
            "lifecycleState": "PUBLISHED",
            "specificContent": {
                "com.linkedin.ugc.ShareContent": share_content
            },
            "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}
        }

        try:
            res = requests.post(url, json=payload, headers=headers, timeout=20)
            data = res.json() if res.content else {}

            if res.status_code in [200, 201] and 'id' in data:
                ugc_id = data['id']
                return {
                    'success': True,
                    'post_id': str(ugc_id),
                    'post_url': f"https://www.linkedin.com/feed/update/{ugc_id}",
                    'error': None,
                    'raw_response': data
                }

            error_msg = data.get('message') or str(data)
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': f"LinkedIn API Error ({res.status_code}): {error_msg}",
                'raw_response': data
            }
        except Exception as e:
            logger.exception("Error executing LinkedIn broadcast")
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': str(e),
                'raw_response': None
            }

    def send_direct_message(self, recipient_id: str, text: str, media_url: str = None, extra_params: dict = None) -> dict:
        access_token = self.creds.get('access_token')
        if not access_token:
            return {
                'success': False,
                'message_id': None,
                'conversation_id': None,
                'error': 'Missing LinkedIn Access Token in configuration / .env',
                'raw_response': None
            }

        url = "https://api.linkedin.com/v2/messages"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json"
        }

        recipient_urn = str(recipient_id)
        if not recipient_urn.startswith("urn:li:"):
            recipient_urn = f"urn:li:person:{recipient_urn}"

        payload = {
            "recipients": [recipient_urn],
            "message": {"body": text}
        }

        try:
            res = requests.post(url, json=payload, headers=headers, timeout=20)
            data = res.json() if res.content else {}

            if res.status_code in [200, 201]:
                msg_id = data.get('id') or data.get('entity', {}).get('id') or str(res.status_code)
                conv_id = data.get('conversation') or data.get('value', {}).get('conversation') or data.get('conversationUrn')
                return {
                    'success': True,
                    'message_id': str(msg_id),
                    'conversation_id': str(conv_id) if conv_id else None,
                    'error': None,
                    'raw_response': data
                }

            error_msg = data.get('message') or str(data)
            return {
                'success': False,
                'message_id': None,
                'conversation_id': None,
                'error': (
                    f"LinkedIn Messaging Error ({res.status_code}): {error_msg}. "
                    "Notice: Direct messaging on LinkedIn requires approved LinkedIn Partner / InMail access."
                ),
                'raw_response': data
            }
        except Exception as e:
            logger.exception("Error sending LinkedIn direct message")
            return {
                'success': False,
                'message_id': None,
                'conversation_id': None,
                'error': str(e),
                'raw_response': None
            }

    def add_comment(self, post_id: str, text: str) -> dict:
        from urllib.parse import quote
        org_or_person_id = self.creds.get('page_or_account_id')
        access_token = self.creds.get('access_token')
        if not org_or_person_id or not access_token or not post_id:
            return {'success': False, 'comment_id': None, 'error': 'Missing LinkedIn credentials or post URN.', 'raw_response': None}

        if str(org_or_person_id).startswith("urn:li:"):
            author_urn = str(org_or_person_id)
        elif str(org_or_person_id).isdigit():
            author_urn = f"urn:li:organization:{org_or_person_id}"
        else:
            author_urn = f"urn:li:person:{org_or_person_id}"

        encoded_urn = quote(str(post_id), safe='')
        url = f"https://api.linkedin.com/v2/socialActions/{encoded_urn}/comments"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json",
        }
        payload = {
            "actor": author_urn,
            "message": {"text": text},
        }
        try:
            res = requests.post(url, json=payload, headers=headers, timeout=20)
            data = res.json() if getattr(res, 'content', None) else {}
            if res.status_code in (200, 201):
                cid = data.get('id') or res.headers.get('x-restli-id') or res.headers.get('X-RestLi-Id')
                return {'success': True, 'comment_id': str(cid) if cid else None, 'error': None, 'raw_response': data}
            err = data.get('message') or str(data)
            return {'success': False, 'comment_id': None, 'error': f"LinkedIn comment failed ({res.status_code}): {err}", 'raw_response': data}
        except Exception as e:
            logger.exception("Error posting LinkedIn comment")
            return {'success': False, 'comment_id': None, 'error': str(e), 'raw_response': None}

