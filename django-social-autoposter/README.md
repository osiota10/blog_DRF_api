# django-social-autoposter

A standalone, modular Django REST Framework package for broadcasting social media posts, sending direct private messages, and scheduling publications across **Facebook Pages & Messenger**, **Instagram Business & Direct**, **WhatsApp Business Cloud API**, **Threads**, **TikTok**, **X (Twitter)**, and **LinkedIn** with unified logging, generic model linking, and environment-based configuration.

Current Version: **`0.12.2`**

---

## 🚀 Key Features

* **Multi-Platform Broadcasting**: Publish content (title, message, link, image, or multiple carousel images) to Facebook, Instagram, Threads, TikTok, Twitter, and LinkedIn simultaneously.
* **Carousel, Video & Multi-Media Posts**:
  * Attach images or videos (`.mp4`, `.mov`, `.webm`, etc.) via `image_url` or `media_urls` (or mixed image + video carousels).
  * **Instagram**: Native Reels (`media_type="REELS"`), image carousels, and mixed image/video carousels (up to 10 slides) with automatic container status polling.
  * **Facebook**: Single Page videos (`/{page_id}/videos`), multi-photo feeds, and mixed photo/video carousels (`attached_media`).
  * **Threads**: Single videos (`media_type="VIDEO"`), image carousels, and mixed image/video carousels (up to 20 slides) with container status polling.
  * **TikTok**: Native video uploads (`PULL_FROM_URL` via `/v2/post/publish/video/init/`) and multi-photo slide carousels (`source_info.photo_images` up to 35 photos).
  * **LinkedIn**: Single & multi-asset image posts (`feedshare-image`) and video posts (`feedshare-video`) via LinkedIn Assets API.
  * **X / Twitter**: Chunked media upload (`media/upload.json` for up to 4 images or `tweet_video` with processing status polling) attached to `POST /2/tweets`.
  * **Google Business Profile (`google_business`)**: Local Posts API (`localPosts`) with `summary`, `callToAction` links, `PHOTO`/`VIDEO` media, and automatic OAuth 2.0 refresh-token renewal.
* **First-Comment Link Posting (`link_in_comment`)**:
  * Pass `"link_in_comment": true` (or set `SOCIAL_AUTO_POST['LINK_IN_COMMENT'] = True`) with a `link_url` to keep the raw link out of the post caption, append `"Full story in the comment below 👇"`, and automatically post `"Full story: <link_url>"` as the first comment/reply on **Facebook**, **Instagram**, **Threads**, **LinkedIn**, and **X / Twitter** (gracefully skipped on TikTok and Google Business Profile, where `callToAction` is used).
* **Direct Messaging (DMs)**: Send direct messages to customers/users across:
  * **WhatsApp Business Cloud API** (text, images, documents, audio, video, templates)
  * **Facebook Messenger** (text, media attachments, Meta message tags)
  * **Instagram Direct Messages** (text, media attachments)
  * **Twitter / X Direct Messages** (API v2 DMs with OAuth 1.0a or OAuth 2.0 User Context)
  * **LinkedIn Messaging** (API v2 messages with recipient member URNs)
* **Built-in Post & DM Scheduling**:
  * Schedule broadcasts and direct messages to be dispatched at any future date/time (`scheduled_at`).
  * Process due posts and messages using a lightweight, built-in Django management command (`python manage.py process_scheduled_social_posts`).
  * Manage scheduled posts via dedicated cancel, reschedule, and publish-now endpoints.
  * No heavy external queue broker (Redis/RabbitMQ/Celery) required by default; runs easily with standard Linux cron, Docker schedulers, or Cloud job runners.
* **Decoupled Architecture**: Can be used by any domain package (`django-drf-blog-api`, `django-drf-coy-apis`, `django-mkt-place-api`, or custom apps).
* **Generic Model Attachment (`GenericForeignKey`)**: Attach social broadcast campaigns and logs to *any* model instance (e.g. `Post`, `Product`, `Event`, or standalone manual broadcasts).
* **Direct REST API Endpoints**: Full API for broadcasting, direct messaging, and schedule management.
* **Non-Blocking Asynchronous Execution**: Dispatches broadcast HTTP network calls in background worker thread pools without slowing down web request-response times.
* **Hybrid Credential Resolution**:
  * Prioritizes database overrides (`SocialPlatformConfig`).
  * Falls back to `.env` configuration via `django-environ` / `settings.py`.
* **Execution Auditing & Delivery Tracking**:
  * `SocialPostLog`: Detailed broadcast logs recording live post URLs, platform post IDs, and error traces.
  * `SocialDirectMessage`: Audit log tracking message status (`pending`, `scheduled`, `delivered`, `failed`, `cancelled`), external message IDs, and conversation IDs.

---

## ⚡ Quick Start

### 1. Installation
```bash
pip install django-social-autoposter
```

### 2. Configure `INSTALLED_APPS`
In your Django `settings.py`:

```python
INSTALLED_APPS = [
    # Core Django apps...
    'rest_framework',
    'django_social_autoposter',
]
```

### 3. Configure `settings.py` (via `django-environ`)
```python
import environ
import os

env = environ.Env()
environ.Env.read_env(os.path.join(BASE_DIR, '.env'))

SOCIAL_AUTO_POST = {
    'FRONTEND_SITE_URL': env.str('FRONTEND_SITE_URL', default='https://yourdomain.com'),
    'FACEBOOK': {
        'ENABLED': env.bool('FACEBOOK_AUTO_POST_ENABLED', default=False),
        'PAGE_ID': env.str('FACEBOOK_PAGE_ID', default=''),
        'ACCESS_TOKEN': env.str('FACEBOOK_PAGE_ACCESS_TOKEN', default=''),
    },
    'INSTAGRAM': {
        'ENABLED': env.bool('INSTAGRAM_AUTO_POST_ENABLED', default=False),
        'ACCOUNT_ID': env.str('INSTAGRAM_ACCOUNT_ID', default=''),
        'ACCESS_TOKEN': env.str('INSTAGRAM_ACCESS_TOKEN', default=''),
    },
    'TWITTER': {
        'ENABLED': env.bool('TWITTER_AUTO_POST_ENABLED', default=False),
        'BEARER_TOKEN': env.str('TWITTER_BEARER_TOKEN', default=''),
        'API_KEY': env.str('TWITTER_API_KEY', default=''),
        'API_SECRET': env.str('TWITTER_API_SECRET', default=''),
        'ACCESS_TOKEN': env.str('TWITTER_ACCESS_TOKEN', default=''),
        'ACCESS_TOKEN_SECRET': env.str('TWITTER_ACCESS_TOKEN_SECRET', default=''),
    },
    'LINKEDIN': {
        'ENABLED': env.bool('LINKEDIN_AUTO_POST_ENABLED', default=False),
        'ORGANIZATION_ID': env.str('LINKEDIN_ORGANIZATION_ID', default=''),
        'ACCESS_TOKEN': env.str('LINKEDIN_ACCESS_TOKEN', default=''),
    },
    'THREADS': {
        'ENABLED': env.bool('THREADS_AUTO_POST_ENABLED', default=False),
        'USER_ID': env.str('THREADS_USER_ID', default=''),
        'ACCESS_TOKEN': env.str('THREADS_ACCESS_TOKEN', default=''),
    },
    'TIKTOK': {
        'ENABLED': env.bool('TIKTOK_AUTO_POST_ENABLED', default=False),
        'ACCOUNT_ID': env.str('TIKTOK_ACCOUNT_ID', default=''),
        'ACCESS_TOKEN': env.str('TIKTOK_ACCESS_TOKEN', default=''),
    },
    'WHATSAPP': {
        'ENABLED': env.bool('WHATSAPP_AUTO_POST_ENABLED', default=False),
        'PHONE_NUMBER_ID': env.str('WHATSAPP_PHONE_NUMBER_ID', default=''),
        'ACCESS_TOKEN': env.str('WHATSAPP_ACCESS_TOKEN', default=''),
    },
    'GOOGLE_BUSINESS': {
        'ENABLED': env.bool('GOOGLE_BUSINESS_AUTO_POST_ENABLED', default=False),
        'LOCATION_NAME': env.str('GOOGLE_BUSINESS_LOCATION_NAME', default=''),  # e.g. accounts/123456/locations/789012
        'ACCESS_TOKEN': env.str('GOOGLE_BUSINESS_ACCESS_TOKEN', default=''),
        'REFRESH_TOKEN': env.str('GOOGLE_BUSINESS_REFRESH_TOKEN', default=''),
        'CLIENT_ID': env.str('GOOGLE_BUSINESS_CLIENT_ID', default=''),
        'CLIENT_SECRET': env.str('GOOGLE_BUSINESS_CLIENT_SECRET', default=''),
    },
}
```

### 4. Setup `.env` File
Create or update `.env` in your project root:

```env
# Frontend Base URL
FRONTEND_SITE_URL=https://yourdomain.com

# Facebook Page API & Messenger
FACEBOOK_AUTO_POST_ENABLED=True
FACEBOOK_PAGE_ID=109876543210
FACEBOOK_PAGE_ACCESS_TOKEN=EAAG...

# Instagram Business API & Direct
INSTAGRAM_AUTO_POST_ENABLED=True
INSTAGRAM_ACCOUNT_ID=17841400000000000
INSTAGRAM_ACCESS_TOKEN=EAAG...

# WhatsApp Business Cloud API
WHATSAPP_AUTO_POST_ENABLED=True
WHATSAPP_PHONE_NUMBER_ID=109876543210987
WHATSAPP_ACCESS_TOKEN=EAAG...

# Threads API (Meta)
THREADS_AUTO_POST_ENABLED=True
THREADS_USER_ID=17841400000000000
THREADS_ACCESS_TOKEN=THQ...

# TikTok Content Posting API (Requires image/video attachment)
TIKTOK_AUTO_POST_ENABLED=True
TIKTOK_ACCOUNT_ID=your_tiktok_username
TIKTOK_ACCESS_TOKEN=act.example...

# Twitter / X API v2 (OAuth 1.0a User Context)
TWITTER_AUTO_POST_ENABLED=True
TWITTER_API_KEY=your_consumer_key
TWITTER_API_SECRET=your_consumer_secret
TWITTER_ACCESS_TOKEN=your_access_token
TWITTER_ACCESS_TOKEN_SECRET=your_access_token_secret

# LinkedIn API v2
LINKEDIN_AUTO_POST_ENABLED=True
LINKEDIN_ORGANIZATION_ID=987654321
LINKEDIN_ACCESS_TOKEN=AQX...
```

> **Important Twitter / X API v2 Authentication Note**:
> Twitter's `POST /2/tweets` endpoint **rejects OAuth 2.0 Application-Only Bearer Tokens** with `403 Forbidden` (`"Authenticating with OAuth 2.0 Application-Only is forbidden for this endpoint"`).
> To post tweets on behalf of an account, you must provide **OAuth 1.0a User Context** tokens (all 4: `API_KEY`, `API_SECRET`, `ACCESS_TOKEN`, `ACCESS_TOKEN_SECRET`) or an OAuth 2.0 User Context Access Token.
>
> ⚠️ **Developer Portal Setting**: In your [X Developer Portal](https://developer.x.com/) under Project & App settings -> **User authentication settings**, ensure the app permissions are set to **"Read and write"** *before* generating or regenerating the Access Token and Access Token Secret. Tokens created under "Read-only" permissions cannot publish tweets!

### 5. Include URL Patterns
In your Django `urls.py`:

```python
from django.urls import path, include

urlpatterns = [
    path('social/', include('django_social_autoposter.urls')),
]
```

### 6. Run Migrations
```bash
python manage.py migrate
```

---

## 🐍 Python Service Usage (From Any Package / App)

### 1. Multi-Platform Broadcast
```python
from django_social_autoposter.services import SocialBroadcastService

# Broadcast to all enabled platforms
broadcast = SocialBroadcastService.broadcast(
    title="Product Launch: Next-Gen Smartphone",
    message="We are thrilled to launch our new smartphone with cutting edge AI capabilities.",
    link_url="https://example.com/products/next-gen",
    image_url="https://res.cloudinary.com/demo/image/upload/sample.jpg", # Or media_urls=["https://...", "https://..."] for carousels
    platforms=['facebook', 'instagram', 'threads', 'tiktok', 'twitter', 'linkedin'], # or None for all enabled
    source_instance=my_product_instance # Optional: attaches audit log to any model instance
)

print("Broadcast ID:", broadcast.id)
```

### 1b. Carousel / Multi-Image Broadcast (Python)
Pass `media_urls` (a list of public image URLs) to publish native multi-image carousels on **Instagram** (up to 10 slides), **Facebook** (multi-photo feed), **Threads** (up to 20 slides), **TikTok** (up to 35 slides), and **LinkedIn** (multi-asset UGC post). If both `image_url` and `media_urls` are provided, they are automatically combined and deduplicated via `broadcast.all_media_urls`.

```python
from django_social_autoposter.services import SocialBroadcastService

carousel_broadcast = SocialBroadcastService.broadcast(
    title="New Collection Lookbook",
    message="Swipe through all highlights from our latest release!",
    link_url="https://example.com/lookbook",
    media_urls=[
        "https://res.cloudinary.com/demo/image/upload/slide1.jpg",
        "https://res.cloudinary.com/demo/image/upload/slide2.jpg",
        "https://res.cloudinary.com/demo/image/upload/slide3.jpg",
    ],
    platforms=['instagram', 'facebook', 'threads', 'tiktok', 'linkedin'],
    scheduled_at=future_time  # Optional: schedule the carousel for later
)
```

### 2. Social Direct Messaging
```python
from django_social_autoposter.services import SocialMessagingService

# Send a WhatsApp message (E.164 phone number)
dm_wa = SocialMessagingService.send_message(
    platform='whatsapp',
    recipient_id='+1234567890',
    message='Your order #4892 has been shipped and is on its way!',
    media_url='https://example.com/tracking_label.pdf',
    extra_params={'media_type': 'document', 'filename': 'tracking.pdf'}
)
print("WhatsApp Status:", dm_wa.status, "External ID:", dm_wa.external_message_id)

# Send an Instagram Direct Message
dm_ig = SocialMessagingService.send_message(
    platform='instagram',
    recipient_id='178414000123456',  # Instagram Scoped User ID
    message='Thanks for reaching out! How can our support team assist you today?'
)

# Send an X / Twitter Direct Message
dm_tw = SocialMessagingService.send_message(
    platform='twitter',
    recipient_id='1850000000000000000',  # X User ID
    message='Here is your requested support ticket update.'
)

# Send a Facebook Messenger Message (with optional Message Tag)
dm_fb = SocialMessagingService.send_message(
    platform='facebook',
    recipient_id='1029384756',  # Page-scoped User ID
    message='Your account details were successfully updated.',
    extra_params={'tag': 'ACCOUNT_UPDATE'}
)
```

### 3. Scheduling Posts & Messages (Python)
```python
from datetime import timedelta
from django.utils import timezone
from django_social_autoposter.services import SocialBroadcastService, SocialMessagingService

# Schedule a broadcast for tomorrow at 9:00 AM
future_time = timezone.now() + timedelta(days=1)

scheduled_broadcast = SocialBroadcastService.broadcast(
    title="Special Announcement",
    message="Big news coming up tomorrow!",
    scheduled_at=future_time,
    platforms=['facebook', 'twitter', 'linkedin']
)
print("Broadcast scheduled with ID:", scheduled_broadcast.id, "Status:", scheduled_broadcast.status)

# Schedule a WhatsApp direct message for next week
scheduled_dm = SocialMessagingService.send_message(
    platform='whatsapp',
    recipient_id='+15551234567',
    message='This is your scheduled follow-up reminder.',
    scheduled_at=timezone.now() + timedelta(days=7)
)
print("DM scheduled with ID:", scheduled_dm.id, "Status:", scheduled_dm.status)
```

---

## ⏰ Background Scheduler Runner (Cron / Task Runner)

To automatically dispatch scheduled broadcasts and direct messages when their `scheduled_at` timestamp arrives, run the built-in management command periodically:

```bash
# Process all due scheduled broadcasts and messages
python manage.py process_scheduled_social_posts

# Preview due items without executing (dry-run)
python manage.py process_scheduled_social_posts --dry-run

# Process only broadcasts or only messages
python manage.py process_scheduled_social_posts --broadcasts-only
python manage.py process_scheduled_social_posts --messages-only
```

### Linux Crontab Example (`crontab -e`)
Run the processor every 5 minutes:
```cron
*/5 * * * * cd /path/to/project && /path/to/venv/bin/python manage.py process_scheduled_social_posts >> /var/log/social_scheduler.log 2>&1
```

---

## 📡 REST API Sitemap

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/social/broadcast/` | `GET` | List past and scheduled broadcasts (`?status=scheduled`). |
| `/social/broadcast/` | `POST` | Compose and dispatch a post immediately or schedule with `scheduled_at`. |
| `/social/broadcast/<id>/` | `GET` | Retrieve details and status logs for a specific broadcast. |
| `/social/broadcast/<id>/cancel/` | `POST` | Cancel a scheduled broadcast. |
| `/social/broadcast/<id>/publish-now/` | `POST` | Force publish a scheduled broadcast immediately. |
| `/social/broadcast/<id>/reschedule/` | `POST` | Update `scheduled_at` for a scheduled broadcast. |
| `/social/configs/` | `GET`, `POST` | List or create database-backed platform credential overrides. |
| `/social/configs/<id>/` | `GET`, `PUT`, `DELETE` | Edit or delete platform credentials. |
| `/social/logs/` | `GET` | Search and filter post execution logs (`?platform=facebook&status=published`). |
| `/social/broadcast/?created_by=<id>` | `GET` | Filter broadcasts by creator user ID (`created_by` / `created_by_details` included in response). |
| `/social/messages/send/` | `POST` | Send a direct message immediately or schedule with `scheduled_at`. |
| `/social/messages/` | `GET` | List logged direct messages (`?platform=whatsapp&status=scheduled`). |
| `/social/messages/<id>/` | `GET`, `DELETE` | Retrieve delivery details or delete a direct message log. |
| `/social/messages/<id>/cancel/` | `POST` | Cancel a scheduled direct message. |
| `/social/messages/<id>/send-now/` | `POST` | Force send a scheduled direct message immediately. |
| `/social/messages/<id>/reschedule/` | `POST` | Update `scheduled_at` for a scheduled direct message. |
| `/social/scheduled/` | `GET` | Unified overview listing upcoming scheduled broadcasts and messages. |
| `/social/temp-media/` | `POST`, `DELETE` | Upload or delete ephemeral media (auto-purged after broadcast completion or 2h expiry). |

---

## 💻 Direct Messaging API Example (Axios / JavaScript)

```javascript
import axios from 'axios';

// 1. Send Direct Message via WhatsApp
async function sendWhatsAppAlert(userToken, recipientPhone, alertMessage) {
  const payload = {
    platform: "whatsapp",
    recipient_id: recipientPhone, // e.g. "+15552345678"
    message: alertMessage,
    media_url: "https://example.com/receipt.pdf", // Optional
    extra_params: { media_type: "document" }
  };

  const response = await axios.post('/social/messages/send/', payload, {
    headers: { Authorization: `Token ${userToken}` }
  });

  console.log("DM Status:", response.data.status); // "delivered" | "failed"
  console.log("External Message ID:", response.data.external_message_id);
}
```

---

## 💻 Direct API Broadcast Example (Axios / JavaScript)

```javascript
import axios from 'axios';

async function publishToAllSocialMedia(userToken) {
  const payload = {
    title: "Major Announcement!",
    message: "We just launched our new mobile application. Download today!",
    link_url: "https://yourwebsite.com/download",
    // Use image_url for a single image, or media_urls for multi-image carousels
    media_urls: [
      "https://res.cloudinary.com/your-cloud/slide-1.jpg",
      "https://res.cloudinary.com/your-cloud/slide-2.jpg"
    ],
    platforms: ["facebook", "twitter", "linkedin", "instagram", "threads", "tiktok"], // or omit to use all enabled
    // scheduled_at: "2026-12-01T10:00:00Z" // Optional ISO-8601 timestamp to schedule
  };

  const response = await axios.post('/social/broadcast/', payload, {
    headers: { Authorization: `Token ${userToken}` }
  });

  console.log("Broadcast Result:", response.data);
}
```

---

## 🔐 Machine-to-Machine Automation (`X-API-Key` / n8n)

Broadcast and publishing endpoints accept **either** standard JWT/Session authentication (`IsAuthenticated`) **or** a user-bound `X-API-Key` header (`AutomationAPIKeyAuthentication` / `HasAutomationAPIKey`):

### Option A: User-Bound API Keys (Recommended)
1. Add the authentication backend to `REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES']` in `settings.py`:
   ```python
   'DEFAULT_AUTHENTICATION_CLASSES': (
       'rest_framework_simplejwt.authentication.JWTAuthentication',
       'django_social_autoposter.authentication.AutomationAPIKeyAuthentication',
   ),
   ```
2. Run `python manage.py migrate`, then create a key tied to a specific user in **Django Admin → Automation API Keys** (the raw `sk_...` key is shown once in a warning banner on creation) or programmatically:
   ```python
   from django.contrib.auth import get_user_model
   from django_social_autoposter.models import AutomationAPIKey

   user = get_user_model().objects.get(email="editor@example.com")
   key_obj, raw_key = AutomationAPIKey.create_key(user=user, name="n8n Production")
   print(raw_key)  # Save in n8n's X-API-Key header (shown only once)
   ```
   Every request using that key authenticates as `user`, updates `last_used_at`, and attributes `created_by` to that user. Uncheck `is_active` in Admin to revoke immediately.

### Option B: Env Fallback (`N8N_AUTOMATION_API_KEY`)
1. Configure `N8N_AUTOMATION_API_KEY = env('N8N_AUTOMATION_API_KEY', default='')` in `settings.py` and `.env`.
2. Requests matching `N8N_AUTOMATION_API_KEY` fall back to the primary superuser/staff account for `created_by`.

`POST /social/broadcast/` accepts both JSON and `multipart/form-data` (for binary image/video uploads, which are uploaded automatically via `temp_media` and auto-purged after completion):

```bash
# JSON
curl -X POST https://your-domain.com/social/broadcast/ \
  -H "X-API-Key: <your-N8N_AUTOMATION_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"title":"Automated Update","message":"Posted from n8n","platforms":["facebook","instagram"]}'

# Multipart / Binary Upload
curl -X POST https://your-domain.com/social/broadcast/ \
  -H "X-API-Key: <your-N8N_AUTOMATION_API_KEY>" \
  -F "title=Automated Update" \
  -F "message=Posted from n8n with image" \
  -F "platforms=instagram,facebook" \
  -F "image=@/path/to/image.jpg"
```

---

## 📄 License
BSD 3-Clause License. Maintained by Osiota Samuel Obrozie.
