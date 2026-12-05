from django.contrib import admin

from reflections.models import Reflection


@admin.register(Reflection)
class ReflectionAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "work", "status", "written_on")
    list_filter = ("status",)
    search_fields = ("title", "user__handle", "work__slug")
    autocomplete_fields = ("user", "work")
