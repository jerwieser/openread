from django.db import transaction

from accounts.models import User


@transaction.atomic
def profile_update(*, user: User, data: dict) -> User:
    """Write the settings form onto the reader."""
    user.name = data["name"].strip()
    user.tagline = data["tagline"].strip()
    user.location = data["location"].strip()
    user.bio = data["bio"]
    user.languages = data["languages"]
    user.study_fields = data["study_fields"]
    user.site_language = data["site_language"]
    user.reading_languages = data["reading_languages"]
    if data.get("clear_photo") and user.photo:
        user.photo.delete(save=False)
        user.photo = ""
    if data.get("photo"):
        if user.photo:
            user.photo.delete(save=False)
        user.photo = data["photo"]
    user.save()
    return user
