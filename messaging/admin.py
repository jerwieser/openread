from django.contrib import admin

from messaging.models import Message


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("sender", "recipient", "created_at", "read_at")
    search_fields = ("body", "sender__handle", "recipient__handle")
    autocomplete_fields = ("sender", "recipient")
