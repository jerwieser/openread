from django.contrib import admin

from bookshelf.models import OwnedWork, Reading


@admin.register(Reading)
class ReadingAdmin(admin.ModelAdmin):
    list_display = ("user", "work", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("user__email", "user__handle", "work__slug")
    autocomplete_fields = ("user", "work")


@admin.register(OwnedWork)
class OwnedWorkAdmin(admin.ModelAdmin):
    list_display = ("user", "work", "created_at")
    autocomplete_fields = ("user", "work")
