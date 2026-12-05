from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from catalogue.models import Work
from common.slugs import unique_slug
from reflections.models import Reflection


@transaction.atomic
def reflection_save(
    *,
    user,
    work: Work,
    title: str,
    body: str,
    status: str,
    reflection: Reflection | None = None,
) -> Reflection:
    if reflection is not None and reflection.user_id != user.id:
        raise PermissionDenied("Only the author can change this reflection.")
    if reflection is None:
        reflection = Reflection(user=user, slug=unique_slug(Reflection, title), work=work)
    reflection.work = work
    reflection.title = title
    reflection.body = body
    reflection.status = status
    if status == Reflection.Status.PUBLISHED and reflection.written_on is None:
        reflection.written_on = timezone.localdate()
    reflection.save()
    return reflection


@transaction.atomic
def reflection_delete(*, user, reflection: Reflection) -> None:
    if reflection.user_id != user.id:
        raise PermissionDenied("Only the author can delete this reflection.")
    reflection.delete()
