from allauth.account.adapter import DefaultAccountAdapter
from django.urls import reverse

from common.slugs import unique_handle


class AccountAdapter(DefaultAccountAdapter):
    def save_user(self, request, user, form, commit=True):
        user = super().save_user(request, user, form, commit=False)
        name = (form.cleaned_data.get("name") or "").strip()
        user.name = name or user.email.split("@", 1)[0]
        if not user.handle:
            user.handle = unique_handle(user.name)
        if not user.reading_languages:
            user.reading_languages = ["en"]
        user.welcome = user.Welcome.PROFILE
        if commit:
            user.save()
        return user

    def get_login_redirect_url(self, request):
        user = request.user
        if user.is_authenticated and user.welcome == user.Welcome.PROFILE:
            return reverse("accounts:welcome")
        if user.is_authenticated and user.welcome == user.Welcome.IMPORT:
            return reverse("accounts:welcome_import")
        return super().get_login_redirect_url(request)
