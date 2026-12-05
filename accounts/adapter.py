from allauth.account.adapter import DefaultAccountAdapter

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
        if commit:
            user.save()
        return user
