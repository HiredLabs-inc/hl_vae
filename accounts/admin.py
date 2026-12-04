from django.contrib import admin

from .models import PendingSignup, Profile

admin.site.register(Profile)


@admin.register(PendingSignup)
class PendingSignupAdmin(admin.ModelAdmin):
    list_display = ["email", "created_at", "last_sent_at", "send_count", "completed_at"]
    list_filter = ["completed_at"]
    search_fields = ["email"]
    readonly_fields = ["created_at"]
