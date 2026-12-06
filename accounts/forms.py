from allauth.account.forms import (
    ChangePasswordForm,
    LoginForm,
    ResetPasswordForm,
    ResetPasswordKeyForm,
    SignupForm,
)
from django import forms
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string

from common.languages import READING_LANGUAGES, clean_language_list, language_name


class ReadingLanguagesWidget(forms.Widget):
    """An ordered list of languages, with a dropdown of every language still available."""

    def render(self, name, value, attrs=None, renderer=None):
        if isinstance(value, list):
            codes = [str(code) for code in value]
        else:
            codes = [part.strip().lower() for part in str(value or "").split(",") if part.strip()]
        codes = [code for code in codes if code in READING_LANGUAGES]
        chosen = [(code, language_name(code)) for code in codes]
        remaining = [(code, language_name(code)) for code in READING_LANGUAGES if code not in codes]
        return render_to_string(
            "accounts/reading_languages.html",
            {
                "name": name,
                "field_id": (attrs or {}).get("id"),
                "codes": codes,
                "chosen": chosen,
                "remaining": remaining,
            },
        )


def style_fields(form) -> None:
    for field in form.fields.values():
        widget = field.widget
        css = "check" if isinstance(widget, forms.CheckboxInput) else "form-control"
        widget.attrs["class"] = css
        if not isinstance(widget, forms.CheckboxInput):
            widget.attrs["placeholder"] = " "


class OpenReadSignupForm(SignupForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        email = self.fields["email"]
        email.label = "Email address"
        email.widget.attrs["placeholder"] = "name@example.com"
        email.widget.attrs["autofocus"] = True
        self.fields["password1"].help_text = ""
        self.fields["password1"].widget.attrs["placeholder"] = "Password"
        self.fields["password2"].label = "Repeat password"
        self.fields["password2"].widget.attrs["placeholder"] = "Repeat password"
        style_fields(self)


class OpenReadLoginForm(LoginForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        login = self.fields["login"]
        login.label = "Email address"
        login.widget.attrs["placeholder"] = "name@example.com"
        self.fields["password"].help_text = ""
        self.fields["password"].widget.attrs["placeholder"] = "Password"
        if "remember" in self.fields:
            self.fields["remember"].label = "Remember me"
        style_fields(self)


class OpenReadResetPasswordForm(ResetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        email = self.fields.get("email")
        if email:
            email.label = "Email address"
            email.widget.attrs["placeholder"] = "name@example.com"
        style_fields(self)


class OpenReadResetPasswordKeyForm(ResetPasswordKeyForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)


class OpenReadChangePasswordForm(ChangePasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)


class ProfileForm(forms.Form):
    name = forms.CharField(max_length=100)
    tagline = forms.CharField(max_length=100, required=False)
    location = forms.CharField(max_length=100, required=False)
    bio = forms.CharField(max_length=600, required=False, widget=forms.Textarea(attrs={"rows": 4}))
    languages = forms.CharField(
        required=False,
        label="Languages you speak",
        help_text="Comma-separated codes, most used first. For example: en, nl.",
    )
    study_fields = forms.CharField(
        required=False,
        label="Fields",
        help_text="What you read toward, separated by commas. At most 10.",
    )
    site_language = forms.CharField(
        required=False,
        label="Site language",
        help_text="The interface is English for now. This is saved for later.",
    )
    reading_languages = forms.CharField(
        required=False,
        label="Reading languages",
        help_text="A book is listed only when it has a title in one of these, the most wanted first.",
        widget=ReadingLanguagesWidget,
    )
    photo = forms.ImageField(required=False)
    clear_photo = forms.BooleanField(required=False, label="Remove photo")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)

    def clean_bio(self) -> str:
        return self.cleaned_data["bio"].strip()

    def clean_languages(self) -> list[str]:
        return clean_language_list(self.cleaned_data["languages"])

    def clean_reading_languages(self) -> list[str]:
        codes = clean_language_list(self.cleaned_data["reading_languages"])
        unknown = [code for code in codes if code not in READING_LANGUAGES]
        if unknown:
            raise ValidationError("Choose a language from the list.")
        return codes

    def clean_site_language(self) -> str:
        codes = clean_language_list(self.cleaned_data["site_language"] or "en", limit=1)
        return codes[0] if codes else "en"

    def clean_study_fields(self) -> list[str]:
        from django.core.exceptions import ValidationError

        parts = []
        for part in self.cleaned_data["study_fields"].split(","):
            text = part.strip()
            if not text:
                continue
            if len(text) > 100:
                raise ValidationError("Each field can be at most 100 characters.")
            if text not in parts:
                parts.append(text)
        if len(parts) > 10:
            raise ValidationError("Choose at most 10 fields.")
        return parts

    def clean_photo(self):
        upload = self.cleaned_data.get("photo")
        if not upload:
            return upload
        from django.core.exceptions import ValidationError
        from PIL import Image, UnidentifiedImageError

        if upload.size > 2_000_000:
            raise ValidationError("Choose a picture smaller than 2 MB.")
        try:
            image = Image.open(upload)
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValidationError("Upload a JPEG, PNG or WebP picture.")
            image.verify()
        except ValidationError:
            raise
        except (UnidentifiedImageError, OSError) as exc:
            raise ValidationError("Upload a JPEG, PNG or WebP picture.") from exc
        upload.seek(0)
        return upload
