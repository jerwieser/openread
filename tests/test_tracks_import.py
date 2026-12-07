from io import BytesIO

import pytest
from PIL import Image

from catalogue.models import Edition, Expression, Work
from tracks.models import Track
from tracks.public import store_catalogue

pytestmark = pytest.mark.django_db


def picture() -> tuple[bytes, str]:
    buffer = BytesIO()
    Image.new("RGB", (2, 3), "red").save(buffer, "JPEG")
    return buffer.getvalue(), "jpg"


def test_a_public_track_brings_its_books_and_cover():
    book = {
        "slug": "rights-of-man",
        "title": "Rights of Man",
        "language": "en",
        "authors": [{"name": "Thomas Paine"}],
        "year": 1791,
        "cover": "https://example.com/rights.jpg",
        "categories": ["philosophy"],
        "difficulty": "approachable",
        "curated": True,
        "olWork": "OL1W",
        "wikidata": "Q1",
        "url": "https://en.wikipedia.org/wiki/Rights_of_Man",
        "titles": {"fr": "Les droits de l'homme"},
    }
    track = {
        "id": "french-revolution",
        "title": "The French Revolution",
        "tagline": "1789 and the birth of modern politics",
        "description": "Burke, then Paine.",
        "tags": ["france", "history"],
        "works": [{"slug": "rights-of-man", "note": "Paine's reply.", "window": None}],
    }
    cover = picture()
    store_catalogue(
        [track],
        {"rights-of-man": book},
        {
            "rights-of-man": {
                "expressions": [{"language": "nl", "title": "Rechten van de mens"}],
                "edition": {"isbn": "9780140390156", "publisher": "Penguin", "year": 1984, "olEdition": "OL9M"},
                "cover": cover,
            }
        },
        {"french-revolution": (b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "svg")},
    )
    work = Work.objects.get(slug="rights-of-man")
    assert work.ol_work == "OL1W"
    assert Expression.objects.filter(work=work, language="nl", title="Rechten van de mens").exists()
    assert Expression.objects.filter(work=work, language="fr").exists()
    edition = Edition.objects.get(isbn="9780140390156")
    assert edition.publisher == "Penguin"
    assert edition.cover.name.endswith(".jpg")
    stored = Track.objects.get(slug="french-revolution")
    assert stored.image.name.endswith(".svg")
    assert stored.stops.get().note == "Paine's reply."

    store_catalogue([track], {"rights-of-man": book}, {}, {})
    assert Work.objects.filter(slug="rights-of-man").count() == 1
    assert Track.objects.filter(slug="french-revolution").count() == 1
    assert stored.stops.count() == 1
