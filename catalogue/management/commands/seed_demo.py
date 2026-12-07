"""A small public-domain catalogue so a fresh database isn't empty."""

from django.core.management.base import BaseCommand

from catalogue.models import Work
from catalogue.services import expression_add, work_create
from tracks.models import Track, TrackStop

TRACKS = [
    {
        "slug": "into-the-russian-novel",
        "title": "Into the Russian novel",
        "tagline": "Four books, and a century of argument",
        "description": "A short track through the Russian novel as it argued with itself.",
        "tags": ["fiction", "classics"],
        "position": 1,
        "books": [
            ("Crime and Punishment", "Fyodor Dostoevsky", 1866, "en", "", "challenging"),
            ("Fathers and Sons", "Ivan Turgenev", 1862, "en", "", "approachable"),
            ("War and Peace", "Leo Tolstoy", 1869, "en", "", "demanding"),
            ("Anna Karenina", "Leo Tolstoy", 1878, "en", "", "challenging"),
        ],
    },
    {
        "slug": "a-first-shelf-of-the-novel",
        "title": "A first shelf of the novel",
        "tagline": "Four English novels to start with",
        "description": "A first shelf: society, a governess, a town, and a boy's expectations.",
        "tags": ["fiction", "classics"],
        "position": 2,
        "books": [
            ("Pride and Prejudice", "Jane Austen", 1813, "en", "", "approachable"),
            ("Jane Eyre", "Charlotte Brontë", 1847, "en", "", "approachable"),
            ("Great Expectations", "Charles Dickens", 1861, "en", "", "approachable"),
            ("Middlemarch", "George Eliot", 1871, "en", "", "demanding"),
        ],
    },
]


class Command(BaseCommand):
    help = "Load a small demo catalogue of public-domain books and two tracks."

    def handle(self, *args, **options):
        if Track.objects.filter(slug="into-the-russian-novel").exists():
            self.stdout.write("Demo catalogue is already loaded.")
            return
        for spec in TRACKS:
            works = []
            for title, author, year, language, english, difficulty in spec["books"]:
                work = work_create(
                    title=title,
                    author_name=author,
                    year=year,
                    language=language,
                    difficulty=difficulty,
                    categories=["classics", "fiction"],
                    is_curated=True,
                )
                if english and language != "en":
                    expression_add(work=work, language="en", title=english)
                works.append(work)
            track = Track.objects.create(
                slug=spec["slug"],
                title=spec["title"],
                tagline=spec["tagline"],
                description=spec["description"],
                tags=spec["tags"],
                position=spec["position"],
            )
            TrackStop.objects.bulk_create(
                [TrackStop(track=track, work=work, position=index) for index, work in enumerate(works, start=1)]
            )
        self.stdout.write(self.style.SUCCESS(f"Loaded {Work.objects.count()} books."))
