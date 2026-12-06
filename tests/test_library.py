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
            "password1": "OpenRead-test-pass-91",
            "password2": "OpenRead-test-pass-91",
        },
    )
    assert response.status_code in {302, 200}
    from accounts.models import User

    user = User.objects.get(email="new@example.com")
    assert user.name == "new"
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


def _with_cover(work, url="https://covers.example/book.jpg"):
    from catalogue.models import Edition

    Edition.objects.create(expression=work.expressions.get(is_original=True), cover_source=url)


def test_a_book_needs_a_language_or_an_edition(client):
    from catalogue.models import Edition, Work
    from catalogue.selectors import with_language_or_edition
    from catalogue.services import work_create

    by_language = work_create(title="Persuasion", author_name="Jane Austen", year=1817)
    by_edition = work_create(title="Emma", author_name="Jane Austen", year=1815)
    by_edition.expressions.update(language="")
    Edition.objects.create(expression=by_edition.expressions.get(), isbn="9780141439587", publisher="Penguin")
    neither = work_create(title="Sanditon", author_name="Jane Austen", year=1817)
    neither.expressions.all().delete()

    slugs = set(with_language_or_edition(Work.objects.all()).values_list("slug", flat=True))
    assert by_language.slug in slugs
    assert by_edition.slug in slugs
    assert neither.slug not in slugs

    _with_cover(by_language)
    page = client.get(reverse("discover"), {"view": "books"}, HTTP_HX_REQUEST="true").content.decode()
    assert "Persuasion" in page
    assert "Sanditon" not in page
    assert "Emma" not in page


def test_books_follow_the_reading_language(client, reader):
    from catalogue.services import work_create

    _with_cover(work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813))
    _with_cover(work_create(title="Aşk mı ve gurur mu", author_name="Jane Austen", year=1813, language="tr"))
    work_create(title="Sense and Sensibility", author_name="Jane Austen", year=1811)

    english = client.get(reverse("discover"), {"view": "books"}, HTTP_HX_REQUEST="true")
    page = english.content.decode()
    assert "Pride and Prejudice" in page
    assert "Sense and Sensibility" not in page
    assert "Aşk mı ve gurur mu" not in page

    reader.reading_languages = ["tr"]
    reader.save(update_fields=["reading_languages"])
    client.force_login(reader)
    turkish = client.get(reverse("discover"), {"view": "books"}, HTTP_HX_REQUEST="true")
    assert "Aşk mı ve gurur mu" in turkish.content.decode()
    assert "Pride and Prejudice" not in turkish.content.decode()


def test_reading_languages_are_a_dropdown(reader_client, reader):
    page = reader_client.get(reverse("accounts:settings"))
    assert b"Add a language" in page.content
    assert b"Turkish" in page.content
    reader_client.post(reverse("accounts:settings"), {"name": "Ada Lovelace", "reading_languages": "tr,en"})
    reader.refresh_from_db()
    assert reader.reading_languages == ["tr", "en"]


def test_search_finds_a_title(client, book):
    _with_cover(book, "https://covers.example/pride.jpg")
    page = client.get(reverse("discover"), {"view": "books", "q": "pride"})
    assert page.status_code == 200
    assert b"Loading books" in page.content
    assert b"Pride and Prejudice" not in page.content

    found = client.get(reverse("discover"), {"view": "books", "q": "pride"}, HTTP_HX_REQUEST="true")
    assert b"Pride and Prejudice" in found.content
    assert b"cover-fallback" in found.content
    assert b"AUSTEN" not in found.content
    assert b"Austen" in found.content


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


def _file(text: str):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile("export.csv", text.encode(), content_type="text/csv")
