from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from messaging.models import Message

OPENREAD = "openread"
WELCOME = (
    "Welcome to OpenRead. Follow a track, keep a bookshelf, and ask someone who has "
    "read a book what they made of it. This note is from OpenRead, so it can't be answered."
)


@transaction.atomic
def welcome_reader(*, user) -> Message:
    existing = Message.objects.filter(sender__isnull=True, recipient=user).first()
    if existing is not None:
        return existing
    return Message.objects.create(sender=None, recipient=user, body=WELCOME)


@transaction.atomic
def message_send(*, sender, recipient, body: str) -> Message:
    if sender.id == recipient.id:
        raise ValidationError("You can't message yourself.")
    if not recipient.is_active:
        raise ValidationError("That reader isn't on OpenRead.")
    recent = timezone.now() - timedelta(hours=1)
    sent = Message.objects.filter(sender=sender, created_at__gte=recent).count()
    if sent >= 30:
        raise ValidationError("That's enough messages for this hour. Try again later.")
    return Message.objects.create(sender=sender, recipient=recipient, body=body)


def mark_read(*, user, other) -> None:
    queryset = Message.objects.filter(recipient=user, read_at__isnull=True)
    if other is None:
        queryset = queryset.filter(sender__isnull=True)
    else:
        queryset = queryset.filter(sender=other)
    queryset.update(read_at=timezone.now())


def thread_for(*, user, other):
    if other is None:
        return Message.objects.filter(sender__isnull=True, recipient=user).order_by("created_at")
    return (
        Message.objects.filter(Q(sender=user, recipient=other) | Q(sender=other, recipient=user))
        .select_related("sender", "recipient")
        .order_by("created_at")
    )


def inbox_for(*, user) -> list[dict]:
    rows = (
        Message.objects.filter(Q(sender=user) | Q(recipient=user))
        .select_related("sender", "recipient")
        .order_by("-created_at")
    )
    unread_senders = set(
        Message.objects.filter(recipient=user, read_at__isnull=True).values_list("sender_id", flat=True)
    )
    seen: set[str] = set()
    items = []
    for message in rows:
        if message.sender_id is None:
            key, other, label = OPENREAD, None, "OpenRead"
        elif message.sender_id == user.id:
            other = message.recipient
            key, label = other.handle, other.name
        else:
            other = message.sender
            key, label = other.handle, other.name
        if key in seen:
            continue
        seen.add(key)
        sender_id = None if other is None else other.id
        items.append(
            {
                "key": key,
                "label": label,
                "other": other,
                "preview": message.body,
                "created_at": message.created_at,
                "unread": sender_id in unread_senders,
            }
        )
    return items
