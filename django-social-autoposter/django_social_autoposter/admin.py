from django.contrib import admin, messages
from .models import SocialPlatformConfig, SocialBroadcast, SocialPostLog, SocialDirectMessage, AutomationAPIKey


class SocialPostLogInline(admin.TabularInline):
    model = SocialPostLog
    extra = 0
    readonly_fields = ('platform', 'status', 'external_post_id', 'external_post_url', 'error_message', 'created_at')
    can_delete = False


@admin.register(SocialPlatformConfig)
class SocialPlatformConfigAdmin(admin.ModelAdmin):
    list_display = ('platform', 'is_enabled', 'page_or_account_id', 'updated_at')
    list_filter = ('is_enabled', 'platform')
    search_fields = ('platform', 'page_or_account_id')


@admin.register(SocialBroadcast)
class SocialBroadcastAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'status', 'scheduled_at', 'published_at', 'media_count', 'message_snippet', 'target_platforms', 'created_at')
    list_filter = ('status', 'created_at', 'scheduled_at')
    search_fields = ('title', 'message')
    inlines = [SocialPostLogInline]

    def media_count(self, obj):
        count = len(obj.all_media_urls)
        return f"{count} media" if count else "Text only"
    media_count.short_description = "Media"

    def message_snippet(self, obj):
        return obj.message[:50] + ("..." if len(obj.message) > 50 else "")
    message_snippet.short_description = "Message"


@admin.register(SocialPostLog)
class SocialPostLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'broadcast', 'platform', 'status', 'external_post_id', 'comment_id', 'comment_error', 'created_at')
    list_filter = ('status', 'platform', 'created_at')
    search_fields = ('platform', 'external_post_id', 'comment_id', 'error_message', 'comment_error')


@admin.register(SocialDirectMessage)
class SocialDirectMessageAdmin(admin.ModelAdmin):
    list_display = ('id', 'platform', 'recipient_id', 'direction', 'status', 'scheduled_at', 'sent_at', 'external_message_id', 'created_at')
    list_filter = ('platform', 'status', 'direction', 'scheduled_at', 'created_at')
    search_fields = ('recipient_id', 'sender_id', 'external_message_id', 'message')


@admin.register(AutomationAPIKey)
class AutomationAPIKeyAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'key_prefix', 'is_active', 'last_used_at', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'key_prefix', 'user__email')
    readonly_fields = ('key_prefix', 'last_used_at', 'created_at')

    def save_model(self, request, obj, form, change):
        if not change:
            raw_key = AutomationAPIKey.generate_raw_key()
            obj.key_prefix = raw_key[:12]
            obj.key_hash = AutomationAPIKey.hash_key(raw_key)
            super().save_model(request, obj, form, change)
            messages.warning(
                request,
                f"API key created for {obj.user}. Copy this key now (it will NOT be shown again): {raw_key}",
            )
        else:
            super().save_model(request, obj, form, change)

