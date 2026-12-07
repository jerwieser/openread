from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from catalogue.models import Work
from catalogue.services import work_create
from suggestions.models import Suggestion


def duplicate_of(suggestion: Suggestion) -> Work | None:
    if suggestion.ol_work:
        found = Work.objects.filter(ol_work=suggestion.ol_work).first()
        if found is not None:
            return found
    return (
        Work.objects.filter(Q(expressions__title__iexact=suggestion.title) & Q(authors__name__iexact=suggestion.author))
        .distinct()
        .first()
    )


@transaction.atomic
def suggestion_open(*, user, data: dict) -> Suggestion:
    return Suggestion.objects.create(
        user=user,
        title=data["title"],
        author=data["author"],
        year=data["year"],
        url=data["url"],
        note=data["note"],
        difficulty=data["difficulty"],
        ol_work=data["ol_work"],
    )


@transaction.atomic
def suggestion_decide(
    *, admin, suggestion: Suggestion, status: str, reason: str = "", difficulty: str = ""
) -> Suggestion:
    if not admin.is_admin:
        raise PermissionDenied("Only an admin can review suggestions.")
    if suggestion.status != Suggestion.Status.PENDING:
        raise ValidationError("That suggestion has already been decided.")
    if status == Suggestion.Status.REJECTED and not reason.strip():
        raise ValidationError("Say why it was turned down.")
    if difficulty:
        suggestion.difficulty = difficulty
    if status == Suggestion.Status.APPROVED:
        existing = duplicate_of(suggestion)
        suggestion.work = existing or work_create(
            title=suggestion.title,
            author_name=suggestion.author,
            year=suggestion.year,
            difficulty=suggestion.difficulty,
            source=Work.Source.SUGGESTION,
            ol_work=suggestion.ol_work or None,
            url=suggestion.url,
            is_curated=True,
        )
    suggestion.status = status
    suggestion.reason = reason.strip()
    suggestion.decided_at = timezone.now()
    suggestion.save()
    return suggestion
