import pytest
from django.urls import reverse

from bookshelf.models import Reading
from messaging.models import Message
from reflections.models import Reflection
from suggestions.models import Suggestion
from tracks.models import TrackFollow
from tracks.services import track_create

pytestmark = pytest.mark.django_db


def test_home_and_health(client):
    assert client.get(reverse("home")).status_code == 200
    health = client.get(reverse("health"))
    assert health.status_code == 200
    assert health.json()["status"] == "ok"


def test_signup_creates_a_reader_and_a_welcome(client):
    response = client.post(
        reverse("account_signup"),
        {
            "email": "new@example.com",
            "name": "New Reader",
            "password1": "OpenRead-test-pass-91",
            "password2": "OpenRead-test-pass-91",
        },
    )
    assert response.status_code in {302, 200}
    from accounts.models import User

    user = User.objects.get(email="new@example.com")
    assert user.handle
    assert Message.objects.filter(recipient=user, sender__isnull=True).exists()


def test_reading_status_and_track_advance(reader_client, reader, book, another_book):
    track = track_create(owner=None, title="Two books", description="A pair.", works=[book, another_book])
    reader_client.post(reverse("tracks:follow", args=[track.slug]), {"state": "following"})
    assert Reading.objects.get(user=reader, work=book).status == Reading.Status.WANT

    reader_client.post(reverse("bookshelf:status", args=[book.slug]), {"status": "finished"})
    assert Reading.objects.get(user=reader, work=another_book).status == Reading.Status.WANT

    reader_client.post(reverse("bookshelf:status", args=[another_book.slug]), {"status": "finished"})
    follow = TrackFollow.objects.get(user=reader, track=track)
    assert follow.state == TrackFollow.State.COMPLETED


def test_skip_moves_the_track_on(reader_client, reader, book, another_book):
    track = track_create(owner=None, title="Skip one", description="", works=[book, another_book])
    reader_client.post(reverse("tracks:follow", args=[track.slug]), {"state": "following"})
    reader_client.post(reverse("tracks:skip", args=[track.slug, book.slug]), {"reason": "know-it"})
    assert Reading.objects.get(user=reader, work=another_book).status == Reading.Status.WANT


def test_only_the_owner_edits_a_track(reader_client, other, book):
    track = track_create(owner=other, title="Grace's list", description="", works=[book])
    response = reader_client.get(reverse("tracks:edit", args=[track.slug]))
    assert response.status_code == 404


def test_search_finds_a_title(client, book):
    response = client.get(reverse("discover"), {"view": "books", "q": "pride"})
    assert response.status_code == 200
    assert b"Pride and Prejudice" in response.content


def test_reflection_is_private_until_published(reader_client, reader, book):
    from django.test import Client

    reader_client.post(
        reverse("reflections:create"),
        {"work": book.slug, "title": "On pride", "body": "It begins with a truth.", "status": "draft"},
    )
    reflection = Reflection.objects.get(user=reader)
    visitor = Client()
    hidden = visitor.get(reverse("reflections:detail", args=[reflection.slug]))
    assert hidden.status_code == 404
    reader_client.post(
        reverse("reflections:edit", args=[reflection.slug]),
        {"work": book.slug, "title": "On pride", "body": "It begins with a truth.", "status": "published"},
    )
    shown = visitor.get(reverse("reflections:detail", args=[reflection.slug]))
    assert shown.status_code == 200


def test_message_between_readers(reader_client, reader, other):
    response = reader_client.post(
        reverse("messaging:thread", args=[other.handle]),
        {"body": "What did you make of the first line?"},
    )
    assert response.status_code == 200
    assert Message.objects.filter(sender=reader, recipient=other).exists()
    inbox = reader_client.get(reverse("messaging:inbox"))
    assert other.name.encode() in inbox.content


def test_suggestion_becomes_a_book(reader_client, client, admin_reader):
    reader_client.post(
        reverse("suggestions:suggest"),
        {
            "title": "Middlemarch",
            "author": "George Eliot",
            "year": "1871",
            "difficulty": "demanding",
            "note": "A town, closely watched.",
            "url": "",
            "ol_work": "",
        },
    )
    suggestion = Suggestion.objects.get()
    assert suggestion.status == Suggestion.Status.PENDING
    client.force_login(admin_reader)
    client.post(
        reverse("suggestions:decide", args=[suggestion.pk]),
        {"status": "approved", "reason": "", "difficulty": "demanding"},
    )
    suggestion.refresh_from_db()
    assert suggestion.status == Suggestion.Status.APPROVED
    assert suggestion.work_id is not None


def test_import_matches_a_title(reader_client, reader, book):
    csv = "Title,Author,Exclusive Shelf\nPride and Prejudice,Jane Austen,read\nMissing Book,Nobody,to-read\n"
    response = reader_client.post(reverse("bookshelf:import"), {"export": _file(csv)})
    assert response.status_code == 200
    assert b"Pride and Prejudice" in response.content
    reader_client.post(reverse("bookshelf:import"), {"confirm": "1"})
    assert Reading.objects.get(user=reader, work=book).status == Reading.Status.FINISHED


def test_migrate_stops_on_the_previous_schema(monkeypatch):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    monkeypatch.setattr(
        "common.management.commands.migrate.previous_openread_schema",
        lambda connection: True,
    )
    with pytest.raises(CommandError, match="make reset-db"):
        call_command("migrate", verbosity=0)


def _file(text: str):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile("export.csv", text.encode(), content_type="text/csv")
