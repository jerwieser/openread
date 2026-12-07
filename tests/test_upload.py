import pytest

from catalogue.models import Work
from catalogue.services import work_create
from catalogue.upload import upload

pytestmark = pytest.mark.django_db


def entry(ol_id, title="Pride and Prejudice", qid="Q170583", author="Jane Austen"):
    return {
        "ol_work": ol_id,
        "wikidata": qid,
        "record": {
            "title": title,
            "author_name": [author],
            "first_publish_year": 1813,
            "cover_i": 42,
            "language": ["eng"],
        },
        "known": {
            "language": "en",
            "titles": {"en": title, "fr": f"{title} (fr)"},
            "authors": [["Q36322", author]],
        },
    }


def test_upload_keeps_one_copy_of_a_book():
    work_create(title="Pride and Prejudice", author_name="Jane Austen", year=1813)
    counts = upload([entry("OL1W"), entry("OL1W"), entry("OL2W")])
    assert counts == {"added": 0, "had": 1, "duplicate": 2}
    assert Work.objects.count() == 1
    work = Work.objects.get()
    assert work.ol_work == "OL1W"
    assert work.other_ol_works == ["OL2W"]

    again = upload([entry("OL1W"), entry("OL2W"), entry("OL3W", title="Emma", qid="Q8092")])
    assert again == {"added": 1, "had": 2, "duplicate": 0}
    assert Work.objects.filter(expressions__title="Emma").count() == 1


def test_dry_run_writes_nothing():
    upload([entry("OL9W", title="Sanditon", qid="Q9")], dry_run=True)
    assert Work.objects.count() == 0
