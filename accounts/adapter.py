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

    def get_signup_redirect_url(self, request):
        return self._setup_url(request) or super().get_signup_redirect_url(request)

    def get_login_redirect_url(self, request):
        return self._setup_url(request) or super().get_login_redirect_url(request)

    def get_email_verification_redirect_url(self, email_address):
        return self._setup_url(self.request) or super().get_email_verification_redirect_url(email_address)

    def _setup_url(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return None
        if user.welcome == user.Welcome.PROFILE:
            return reverse("accounts:welcome")
        if user.welcome == user.Welcome.IMPORT:
            return reverse("accounts:welcome_import")
        return None
