from django.conf import settings
from django.db import models
from django.urls import reverse

from common.models import TimeStampedModel


class Reflection(TimeStampedModel):
    """An essay a reader writes about a work."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    slug = models.SlugField(max_length=120, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reflections")
    work = models.ForeignKey("catalogue.Work", on_delete=models.CASCADE, related_name="reflections")
    title = models.CharField(max_length=200)
    body = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    written_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "reflections"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["draft", "published"]),
                name="reflections_status_known",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("reflections:detail", kwargs={"slug": self.slug})
