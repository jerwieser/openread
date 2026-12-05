from django.conf import settings
from django.db import models

from common.models import TimeStampedModel


class Suggestion(TimeStampedModel):
    """A work a reader asked us to add. An admin approves it, which adds the work, or rejects it."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="suggestions")
    title = models.CharField(max_length=300)
    author = models.CharField(max_length=200)
    year = models.IntegerField(null=True, blank=True)
    url = models.URLField(blank=True)
    note = models.TextField(blank=True)
    difficulty = models.CharField(max_length=20, default="challenging")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reason = models.TextField(blank=True)
    work = models.ForeignKey(
        "catalogue.Work",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="suggestions",
    )
    ol_work = models.CharField(max_length=20, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "suggestions"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "approved", "rejected"]),
                name="suggestions_status_known",
            ),
            models.CheckConstraint(
                condition=models.Q(difficulty__in=["approachable", "challenging", "demanding"]),
                name="suggestions_difficulty_known",
            ),
        ]

    def __str__(self) -> str:
        return self.title
