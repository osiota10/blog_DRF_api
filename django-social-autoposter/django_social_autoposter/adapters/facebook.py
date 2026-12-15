import requests
import logging
from .base import BaseSocialAdapter

logger = logging.getLogger(__name__)


class FacebookAdapter(BaseSocialAdapter):
    platform_name = "facebook"
    supports_comments = True

    def publish(self, broadcast) -> dict:
        page_id = self.creds.get('page_or_account_id')
        access_token = self.creds.get('access_token')

        if not page_id or not access_token:
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': 'Missing Facebook Page ID or Access Token in configuration / .env',
                'raw_response': None
            }

        message_parts = []
        if broadcast.title:
            message_parts.append(broadcast.title)
        if broadcast.message:
            message_parts.append(broadcast.message)
        use_comment_cta = self.should_put_link_in_comment(broadcast)
        if use_comment_cta:
            message_parts.append(self.LINK_IN_COMMENT_CTA)
        message = "\n\n".join(filter(None, message_parts))

        extra_data = getattr(broadcast, 'extra_data', None) or {}
        media_list = self.get_media_list(broadcast)
        attach_link = bool(broadcast.link_url) and not use_comment_cta

        # Case 1: Multi-media carousel / album (2 or more images/videos, without overriding link_url)
        if len(media_list) > 1 and not attach_link:
            attached_ids = []
            for item_url in media_list:
                if self.is_video_url(item_url):
                    vid_upload_url = f"https://graph.facebook.com/v19.0/{page_id}/videos"
                    m_res = requests.post(vid_upload_url, data={
                        'file_url': item_url,
                        'published': 'false',
                        'access_token': access_token,
                    }, timeout=30)
                else:
                    photo_upload_url = f"https://graph.facebook.com/v19.0/{page_id}/photos"
                    m_res = requests.post(photo_upload_url, data={
                        'url': item_url,
                        'published': 'false',
                        'temporary': 'true',
                        'access_token': access_token,
                    }, timeout=20)
                m_data = m_res.json() if m_res.content else {}
                if m_res.status_code == 200 and 'id' in m_data:
                    attached_ids.append(m_data['id'])
                else:
                    logger.warning("Failed to upload unpublished Facebook media: %s", m_data)

            import json
            url = f"https://graph.facebook.com/v19.0/{page_id}/feed"
            payload = {
                'message': message,
                'access_token': access_token,
            }
            if attached_ids:
                for i, mid in enumerate(attached_ids):
                    payload[f'attached_media[{i}]'] = json.dumps({'media_fbid': mid})

        # Case 2: Single media post (video or photo, no link)
        elif len(media_list) == 1 and not attach_link:
            single_url = media_list[0]
            if self.is_video_url(single_url, extra_data):
                url = f"https://graph.facebook.com/v19.0/{page_id}/videos"
                payload = {
                    'file_url': single_url,
                    'description': message,
                    'access_token': access_token,
                }
                if broadcast.title:
                    payload['title'] = broadcast.title[:255]
            else:
                url = f"https://graph.facebook.com/v19.0/{page_id}/photos"
                payload = {
                    'url': single_url,
                    'caption': message,
                    'access_token': access_token,
                }

        # Case 3: Feed post with link or plain text
        else:
            url = f"https://graph.facebook.com/v19.0/{page_id}/feed"
            payload = {
                'message': message,
                'access_token': access_token,
            }
            if attach_link:
                payload['link'] = broadcast.link_url

        try:
            res = requests.post(url, data=payload, timeout=20)
            data = res.json()
            if res.status_code == 200 and ('id' in data or 'post_id' in data):
                post_id = data.get('post_id') or data.get('id')
                return {
                    'success': True,
                    'post_id': str(post_id),
                    'post_url': f"https://facebook.com/{post_id}",
                    'error': None,
                    'raw_response': data
                }
            error_msg = data.get('error', {}).get('message') if isinstance(data.get('error'), dict) else str(data)
            return {
                'success': False,
                'post_id': None,
                'post_url': None,
                'error': f"Facebook API Error: {error_msg}",
                'raw_response': data
            }
        except Exception as e:
            logger.exception("Error executing Facebook broadcast")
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
                'error': 'Missing Facebook Page Access Token in configuration / .env',
                'raw_response': None
            }

        url = "https://graph.facebook.com/v19.0/me/messages"
        params = extra_params or {}

        payload = {
            'recipient': {'id': str(recipient_id)},
            'access_token': access_token,
        }

        # Handle Message Tag or Standard Response
        if params.get('tag'):
            payload['messaging_type'] = 'MESSAGE_TAG'
            payload['tag'] = params['tag']
        else:
            payload['messaging_type'] = params.get('messaging_type', 'RESPONSE')

        if media_url:
            payload['message'] = {
                'attachment': {
                    'type': params.get('attachment_type', 'image'),
                    'payload': {'url': media_url, 'is_reusable': True}
                }
            }
        else:
            payload['message'] = {'text': text}

        try:
            res = requests.post(url, json=payload, timeout=20)
            data = res.json() if res.content else {}

            if res.status_code == 200 and 'message_id' in data:
                return {
                    'success': True,
                    'message_id': str(data['message_id']),
                    'conversation_id': None,
                    'error': None,
                    'raw_response': data
                }

            err_dict = data.get('error', {}) if isinstance(data.get('error'), dict) else {}
            error_msg = err_dict.get('message') or str(data)
            error_subcode = err_dict.get('error_subcode')
            if error_subcode in [2018001, 2018028] or 'window' in error_msg.lower():
                error_msg += " (Note: Outside 24-hour standard messaging window. Use an approved Meta Message Tag such as ACCOUNT_UPDATE, CONFIRMED_EVENT_UPDATE, or POST_PURCHASE_UPDATE in extra_params={'tag': '...'})."

            return {
                'success': False,
                'message_id': None,
                'conversation_id': None,
                'error': f"Facebook Messenger Error ({res.status_code}): {error_msg}",
                'raw_response': data
            }
        except Exception as e:
            logger.exception("Error sending Facebook direct message")
            return {
                'success': False,
                'message_id': None,
                'conversation_id': None,
                'error': str(e),
                'raw_response': None
            }

    def add_comment(self, post_id: str, text: str) -> dict:
        access_token = self.creds.get('access_token')
        if not access_token or not post_id:
            return {'success': False, 'comment_id': None, 'error': 'Missing Facebook Access Token or post_id.', 'raw_response': None}
        url = f"https://graph.facebook.com/v19.0/{post_id}/comments"
        try:
            res = requests.post(url, data={'message': text, 'access_token': access_token}, timeout=20)
            data = res.json() if getattr(res, 'content', None) else {}
            if res.status_code == 200 and 'id' in data:
                return {'success': True, 'comment_id': str(data['id']), 'error': None, 'raw_response': data}
            err = data.get('error', {}).get('message') if isinstance(data.get('error'), dict) else str(data)
            return {'success': False, 'comment_id': None, 'error': f"Facebook comment failed ({res.status_code}): {err}", 'raw_response': data}
        except Exception as e:
            logger.exception("Error posting Facebook comment")
            return {'success': False, 'comment_id': None, 'error': str(e), 'raw_response': None}

