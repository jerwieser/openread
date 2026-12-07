import pytest

from catalogue.complete import apply_titles, edition_from_open_library, fill, save_editions
from catalogue.models import Edition, Expression, Work
from catalogue.services import work_create

pytestmark = pytest.mark.django_db


def test_titles_add_the_other_languages():
    work = work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813)
    work.wikidata = "Q170583"
    work.save(update_fields=["wikidata"])
    added = apply_titles(
        work, "en", {"en": "Pride and Prejudice", "tr": "Aşk mı ve gurur mu", "fr": "Orgueil et préjugés"}
    )
    assert added == 2
    assert set(Expression.objects.filter(work=work).values_list("language", flat=True)) == {"en", "tr", "fr"}
    assert Expression.objects.get(work=work, is_original=True).language == "en"


def test_a_curated_title_stays():
    work = work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813)
    work.is_curated = True
    work.save(update_fields=["is_curated"])
    apply_titles(work, "en", {"en": "A different title", "nl": "Trots en vooroordeel"})
    assert Expression.objects.get(work=work, language="en").title == "Pride and Prejudice"
    assert Expression.objects.get(work=work, language="nl").title == "Trots en vooroordeel"


def test_editions_land_on_their_language():
    work = work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813)
    records = [
        edition_from_open_library(
            {
                "key": "/books/OL1M",
                "languages": [{"key": "/languages/eng"}],
                "isbn_13": ["978-0-14-143951-8"],
                "publishers": ["Penguin"],
                "publish_date": "2003",
            }
        ),
        edition_from_open_library(
            {
                "key": "/books/OL2M",
                "languages": [{"key": "/languages/tur"}],
                "publishers": ["İş Bankası"],
                "publish_date": "2016",
            }
        ),
        edition_from_open_library(
            {"key": "/books/OL3M", "languages": [{"key": "/languages/eng"}, {"key": "/languages/fre"}]}
        ),
    ]
    assert save_editions(work, records) == 2
    assert save_editions(work, records) == 0
    english = Edition.objects.get(ol_edition="OL1M")
    assert english.expression.language == "en"
    assert english.isbn == "9780141439518"
    assert english.publisher == "Penguin"
    assert english.year == 2003
    assert Edition.objects.get(ol_edition="OL2M").expression.language == "tr"
    assert not Edition.objects.filter(ol_edition="OL3M").exists()


def test_fill_uses_what_the_services_return():
    work = work_create(title="Emma", author_name="Jane Austen", year=1815, ol_work="OL1W")
    work.wikidata = "Q8092"
    work.save(update_fields=["wikidata", "updated_at"])

    def titles(items):
        assert items == ["Q8092"]
        return {"Q8092": {"language": "en", "titles": {"en": "Emma", "de": "Emma (de)"}}}

    def editions(ol_id):
        assert ol_id == "OL1W"
        return [
            {
                "key": "/books/OL9M",
                "languages": [{"key": "/languages/ger"}],
                "publishers": ["Reclam"],
                "publish_date": "1990",
            }
        ]

    counts = fill(pause=0, fetch_titles=titles, fetch_editions=editions, write=lambda *_args: None)
    assert counts["editions"] == 1
    assert Expression.objects.filter(work=work, language="de").exists()
    assert Edition.objects.get(ol_edition="OL9M").expression.language == "de"

    def refuse(_ol_id):
        raise AssertionError("fetched")

    again = fill(pause=0, fetch_titles=titles, fetch_editions=refuse, write=lambda *_args: None)
    assert again["editions"] == 0
    assert Work.objects.get(pk=work.pk).wikidata == "Q8092"
