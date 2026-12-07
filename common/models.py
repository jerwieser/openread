from django.db import models


class TimeStampedModel(models.Model):
    """created_at is set once; updated_at moves on every save."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
