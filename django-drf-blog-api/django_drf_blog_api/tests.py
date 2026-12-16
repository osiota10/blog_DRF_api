from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status
from unittest.mock import patch
from .models import MagazineSeries, Post, Category, SocialPlatformConfig, SocialPostLog
from .signals import dispatch_social_posts
from .social_posters import ThreadsPoster, TikTokPoster, LinkedInPoster, InstagramPoster

User = get_user_model()


class MagazineSeriesAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_superuser(
            email='admin@example.com', password='password123'
        )
        self.client.force_authenticate(user=self.user)

    def test_magazine_series_crud(self):
        # 1. Create Magazine (POST)
        res = self.client.post('/django_drf_blog_api/magazines/', {
            'series_number': 'Series 42',
            'edition_code': 'VOL. 42 • NO. 01',
            'date': 'January 2026',
            'title': 'Tech Innovation Magazine',
            'subtitle': 'The future of AI and software',
            'editorial_summary': 'Full summary here'
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        mag_id = res.data['id']
        mag_slug = res.data['slug']

        # 2. List Magazines (GET)
        res = self.client.get('/django_drf_blog_api/magazines/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # 3. Retrieve Detail by Slug & PK (GET)
        res_slug = self.client.get(f'/django_drf_blog_api/magazines/{mag_slug}/')
        self.assertEqual(res_slug.status_code, status.HTTP_200_OK)
        res_pk = self.client.get(f'/django_drf_blog_api/magazines/{mag_id}/')
        self.assertEqual(res_pk.status_code, status.HTTP_200_OK)

        # 4. Update Magazine (PATCH)
        res_update = self.client.patch(f'/django_drf_blog_api/magazines/{mag_id}/', {
            'title': 'Updated Tech Magazine'
        })
        self.assertEqual(res_update.status_code, status.HTTP_200_OK)
        self.assertEqual(res_update.data['title'], 'Updated Tech Magazine')

        # 5. Delete Magazine (DELETE)
        res_delete = self.client.delete(f'/django_drf_blog_api/magazines/{mag_id}/')
        self.assertEqual(res_delete.status_code, status.HTTP_204_NO_CONTENT)


class SocialAutoPosterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_superuser(
            email='social_admin@example.com', password='password123'
        )
        self.client.force_authenticate(user=self.user)
        self.category = Category.objects.create(name='Tech')

    def test_social_platform_config_crud(self):
        res = self.client.post('/django_drf_blog_api/social-configs/', {
            'platform': 'facebook',
            'is_enabled': True,
            'page_or_account_id': '123456789',
            'access_token': 'test_token_123'
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        res_list = self.client.get('/django_drf_blog_api/social-configs/')
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_list.data), 1)

    @patch('django_drf_blog_api.social_posters.FacebookPoster.publish')
    def test_dispatch_social_posts_trigger(self, mock_publish):
        mock_publish.return_value = {
            'success': True,
            'post_id': 'fb_12345',
            'post_url': 'https://facebook.com/fb_12345'
        }
        SocialPlatformConfig.objects.create(
            platform='facebook',
            is_enabled=True,
            page_or_account_id='987654321',
            access_token='token'
        )
        post = Post.objects.create(
            title='Breaking AI News',
            content='AI is evolving rapidly.',
            category=self.category
        )
        dispatch_social_posts(post.id)

        log = SocialPostLog.objects.filter(post=post, platform='facebook').first()
        self.assertIsNotNone(log)
        self.assertEqual(log.status, 'published')
        self.assertEqual(log.external_post_id, 'fb_12345')

    @patch('requests.post')
    def test_threads_and_tiktok_posters(self, mock_post):
        post = Post.objects.create(
            title='Threads and TikTok Update',
            content='Publishing across more channels.',
            featured_image_url='https://example.com/cover.jpg',
            category=self.category
        )

        # Threads poster test
        threads_poster = ThreadsPoster({
            'page_or_account_id': 'th_user_1',
            'access_token': 'th_token_1'
        })
        mock_container = patch('requests.post').start()
        mock_res1 = type('Response', (), {'status_code': 200, 'content': b'{"id": "c1"}', 'json': lambda s: {"id": "c1"}})()
        mock_res2 = type('Response', (), {'status_code': 200, 'content': b'{"id": "p1"}', 'json': lambda s: {"id": "p1"}})()
        mock_container.side_effect = [mock_res1, mock_res2]

        res_th = threads_poster.publish(post, 'https://example.com/blog/1')
        self.assertTrue(res_th['success'])
        self.assertEqual(res_th['post_id'], 'p1')

        # TikTok poster test
        tiktok_poster = TikTokPoster({
            'page_or_account_id': 'tt_user_1',
            'access_token': 'tt_token_1'
        })
        mock_tt_res = type('Response', (), {
            'status_code': 200,
            'content': b'{"data": {"publish_id": "tt_pub_1"}, "error": {"code": "ok"}}',
            'json': lambda s: {"data": {"publish_id": "tt_pub_1"}, "error": {"code": "ok"}}
        })()
        mock_container.side_effect = None
        mock_container.return_value = mock_tt_res

        res_tt = tiktok_poster.publish(post, 'https://example.com/blog/1')
        self.assertTrue(res_tt['success'])
        self.assertEqual(res_tt['post_id'], 'tt_pub_1')
        patch.stopall()

    @patch('requests.post')
    def test_instagram_poster_carousel(self, mock_post):
        post = Post.objects.create(
            title='Instagram Carousel News',
            content='Multiple slides in blog post.',
            featured_image_url='https://example.com/slide1.jpg',
            category=self.category
        )
        post.gallery_images = ['https://example.com/slide2.jpg']

        ig_poster = InstagramPoster({
            'page_or_account_id': 'ig_act_99',
            'access_token': 'ig_tok_99'
        })

        mock_c1 = type('Response', (), {'status_code': 200, 'content': b'{"id": "ig_c1"}', 'json': lambda s: {"id": "ig_c1"}})()
        mock_c2 = type('Response', (), {'status_code': 200, 'content': b'{"id": "ig_c2"}', 'json': lambda s: {"id": "ig_c2"}})()
        mock_parent = type('Response', (), {'status_code': 200, 'content': b'{"id": "ig_parent"}', 'json': lambda s: {"id": "ig_parent"}})()
        mock_pub = type('Response', (), {'status_code': 200, 'content': b'{"id": "ig_pub_done"}', 'json': lambda s: {"id": "ig_pub_done"}})()
        mock_post.side_effect = [mock_c1, mock_c2, mock_parent, mock_pub]

        res = ig_poster.publish(post, 'https://example.com/blog/carousel')
        self.assertTrue(res['success'])
        self.assertEqual(res['post_id'], 'ig_pub_done')

    @patch('requests.put')
    @patch('requests.get')
    @patch('requests.post')
    def test_linkedin_poster_with_image_and_article(self, mock_post, mock_get, mock_put):
        post_with_image = Post.objects.create(
            title='AI Advances in 2026',
            excerpt='A breakthrough year for AI agents.',
            featured_image_url='https://example.com/ai_image.png',
            category=self.category
        )

        linkedin_poster = LinkedInPoster({
            'page_or_account_id': '12345678',
            'access_token': 'li_test_tok'
        })

        # Mock image download & asset status check
        mock_get_res = type('Response', (), {
            'status_code': 200,
            'content': b'image_data',
            'json': lambda s=None: {'recipes': [{'status': 'AVAILABLE'}]}
        })()
        mock_get.return_value = mock_get_res

        # Mock registerUpload and ugcPosts
        mock_reg_res = type('Response', (), {
            'status_code': 200,
            'content': b'{"value": {"asset": "urn:li:digitalmediaAsset:li_img_123", "uploadMechanism": {"com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest": {"uploadUrl": "https://upload.linkedin.com/image"}}}}',
            'json': lambda s: {
                "value": {
                    "asset": "urn:li:digitalmediaAsset:li_img_123",
                    "uploadMechanism": {
                        "com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest": {
                            "uploadUrl": "https://upload.linkedin.com/image"
                        }
                    }
                }
            }
        })()
        mock_ugc_res = type('Response', (), {
            'status_code': 201,
            'content': b'{"id": "urn:li:share:li_post_789"}',
            'json': lambda s: {"id": "urn:li:share:li_post_789"}
        })()
        mock_post.side_effect = [mock_reg_res, mock_ugc_res]

        mock_put_res = type('Response', (), {'status_code': 201, 'content': b''})()
        mock_put.return_value = mock_put_res

        res = linkedin_poster.publish(post_with_image, 'https://example.com/blog/ai-advances')
        self.assertTrue(res['success'])
        self.assertEqual(res['post_id'], 'urn:li:share:li_post_789')
        self.assertIn("https://www.linkedin.com/feed/update/urn:li:share:li_post_789", res['post_url'])

        # Verify UGC payload had IMAGE media category
        ugc_call = mock_post.call_args_list[1]
        payload = ugc_call[1]['json']
        share_content = payload['specificContent']['com.linkedin.ugc.ShareContent']
        self.assertEqual(share_content['shareMediaCategory'], 'IMAGE')
        self.assertEqual(share_content['media'][0]['media'], 'urn:li:digitalmediaAsset:li_img_123')

    @patch('requests.get')
    @patch('requests.post')
    def test_instagram_poster_video_carousel(self, mock_post, mock_get):
        post_mix = Post.objects.create(
            title='Video + Image Carousel',
            excerpt='Mixed media post.',
            featured_image_url='https://example.com/cover.jpg',
            category=self.category
        )
        post_mix.video_url = 'https://example.com/reel.mp4'

        ig_poster = InstagramPoster({
            'page_or_account_id': 'ig_999',
            'access_token': 'ig_tok'
        })

        mock_get_res = type('Response', (), {
            'status_code': 200,
            'content': b'{"status_code": "FINISHED"}',
            'json': lambda s=None: {'status_code': 'FINISHED'}
        })()
        mock_get.return_value = mock_get_res

        r_c1 = type('Response', (), {'status_code': 200, 'content': b'{"id": "c1"}', 'json': lambda s=None: {'id': 'c1'}})()
        r_c2 = type('Response', (), {'status_code': 200, 'content': b'{"id": "c2"}', 'json': lambda s=None: {'id': 'c2'}})()
        r_p = type('Response', (), {'status_code': 200, 'content': b'{"id": "p1"}', 'json': lambda s=None: {'id': 'p1'}})()
        r_pub = type('Response', (), {'status_code': 200, 'content': b'{"id": "ig_post_1"}', 'json': lambda s=None: {'id': 'ig_post_1'}})()
        mock_post.side_effect = [r_c1, r_c2, r_p, r_pub]

        res = ig_poster.publish(post_mix, 'https://example.com/blog/video-image')
        self.assertTrue(res['success'])
        self.assertEqual(mock_post.call_args_list[1][1]['data']['media_type'], 'VIDEO')
        self.assertEqual(mock_post.call_args_list[1][1]['data']['video_url'], 'https://example.com/reel.mp4')
        self.assertEqual(mock_post.call_args_list[2][1]['data']['media_type'], 'CAROUSEL')


class BlogAutomationAPIKeyTests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.admin = User.objects.create_superuser(
            email='blogadmin@example.com', password='password123'
        )
        self.category = Category.objects.create(name='Automation')

    @patch('django_drf_blog_api.signals.trigger_social_auto_post')
    def test_post_create_with_api_key_and_fallback_author(self, _mock_sig):
        from django.test import override_settings

        with override_settings(N8N_AUTOMATION_API_KEY='blog-n8n-secret'):
            # Unauthenticated without header -> 401
            r_unauth = self.client.post('/django_drf_blog_api/post', {
                'title': 'Blocked', 'content': 'No key', 'category': self.category.id
            }, format='json')
            self.assertEqual(r_unauth.status_code, 401)

            # Wrong key -> 401
            r_bad = self.client.post('/django_drf_blog_api/post', {
                'title': 'Blocked', 'content': 'Bad key', 'category': self.category.id
            }, format='json', HTTP_X_API_KEY='wrong')
            self.assertEqual(r_bad.status_code, 401)

            # Valid key -> 201 and falls back to primary admin author
            r_ok = self.client.post('/django_drf_blog_api/post', {
                'title': 'n8n Blog Post',
                'content': '<p>Automated content</p>',
                'category': self.category.id,
            }, format='json', HTTP_X_API_KEY='blog-n8n-secret')
            self.assertEqual(r_ok.status_code, 201)
            created = Post.objects.get(id=r_ok.data['id'])
            self.assertEqual(created.author.user_id, self.admin.id)

        # Empty configured key -> 401
        with override_settings(N8N_AUTOMATION_API_KEY=''):
            r_empty = self.client.post('/django_drf_blog_api/post', {
                'title': 'Blocked', 'content': 'Empty cfg', 'category': self.category.id
            }, format='json', HTTP_X_API_KEY='blog-n8n-secret')
            self.assertEqual(r_empty.status_code, 401)

    @patch('django_drf_blog_api.signals.trigger_social_auto_post')
    def test_post_create_with_user_bound_api_key(self, _mock_sig):
        from django_social_autoposter.models import AutomationAPIKey

        editor = User.objects.create_user(
            email='editor_key@example.com', password='password123'
        )
        _, raw_key = AutomationAPIKey.create_key(user=editor, name='Editor n8n Key')

        r_ok = self.client.post('/django_drf_blog_api/post', {
            'title': 'Editor Key Post',
            'content': '<p>Authored by editor</p>',
            'category': self.category.id,
        }, format='json', HTTP_X_API_KEY=raw_key)
        self.assertEqual(r_ok.status_code, 201)
        created = Post.objects.get(id=r_ok.data['id'])
        self.assertEqual(created.author.user_id, editor.id)

    @patch('django_drf_blog_api.signals.trigger_social_auto_post')
    def test_resilient_category_resolver(self, _mock_sig):
        from django.test import override_settings

        with override_settings(N8N_AUTOMATION_API_KEY='cat-secret'):
            # 1. Omitted category -> defaults to and creates "Tech News"
            r_default = self.client.post('/django_drf_blog_api/post', {
                'title': 'Default Cat Post',
                'content': '<p>Body</p>',
            }, format='json', HTTP_X_API_KEY='cat-secret')
            self.assertEqual(r_default.status_code, 201)
            default_post = Post.objects.get(id=r_default.data['id'])
            self.assertEqual(default_post.category.name, 'Tech News')

            # 2. Case-insensitive match reuses existing "Tech News"
            r_ci = self.client.post('/django_drf_blog_api/post', {
                'title': 'Case Insensitive Cat',
                'content': '<p>Body</p>',
                'category': 'tech news',
            }, format='json', HTTP_X_API_KEY='cat-secret')
            self.assertEqual(r_ci.status_code, 201)
            self.assertEqual(Post.objects.get(id=r_ci.data['id']).category_id, default_post.category_id)

            # 3. Unknown category string -> auto-creates title-cased category
            r_new = self.client.post('/django_drf_blog_api/post', {
                'title': 'New Cat Post',
                'content': '<p>Body</p>',
                'category': 'ai agents',
            }, format='json', HTTP_X_API_KEY='cat-secret')
            self.assertEqual(r_new.status_code, 201)
            self.assertEqual(Post.objects.get(id=r_new.data['id']).category.name, 'Ai Agents')

            # 4. Numeric ID lookup
            r_id = self.client.post('/django_drf_blog_api/post', {
                'title': 'Numeric Cat Post',
                'content': '<p>Body</p>',
                'category': self.category.id,
            }, format='json', HTTP_X_API_KEY='cat-secret')
            self.assertEqual(r_id.status_code, 201)
            self.assertEqual(Post.objects.get(id=r_id.data['id']).category_id, self.category.id)

    @patch('django_drf_blog_api.signals.dispatch_social_posts')
    def test_post_to_social_flag_controls_auto_posting(self, mock_dispatch):
        from django.test import override_settings

        with override_settings(N8N_AUTOMATION_API_KEY='social-flag-key'):
            # 1. post_to_social=False (JSON) -> does NOT trigger social auto-post
            r_skip = self.client.post('/django_drf_blog_api/post', {
                'title': 'Silent Post JSON',
                'content': '<p>Body</p>',
                'category': self.category.id,
                'post_to_social': False,
            }, format='json', HTTP_X_API_KEY='social-flag-key')
            self.assertEqual(r_skip.status_code, 201)
            self.assertFalse(r_skip.data['post_to_social'])
            mock_dispatch.assert_not_called()

            # 2. post_to_social="false" (multipart/form-data) -> does NOT trigger social auto-post
            r_skip_mp = self.client.post('/django_drf_blog_api/post', {
                'title': 'Silent Post Multipart',
                'content': '<p>Body</p>',
                'category': self.category.id,
                'post_to_social': 'false',
            }, format='multipart', HTTP_X_API_KEY='social-flag-key')
            self.assertEqual(r_skip_mp.status_code, 201)
            self.assertFalse(r_skip_mp.data['post_to_social'])
            mock_dispatch.assert_not_called()

            # 3. Default (omitted) -> post_to_social=True and triggers social auto-post
            r_default = self.client.post('/django_drf_blog_api/post', {
                'title': 'Auto Post Default',
                'content': '<p>Body</p>',
                'category': self.category.id,
            }, format='json', HTTP_X_API_KEY='social-flag-key')
            self.assertEqual(r_default.status_code, 201)
            self.assertTrue(r_default.data['post_to_social'])
            mock_dispatch.assert_called_once_with(r_default.data['id'])
