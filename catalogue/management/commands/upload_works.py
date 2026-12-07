"""Add the works saved under data/openlibrary/ to the database.

    python manage.py upload_works data/openlibrary/jane-austen-OL21594A.json
    python manage.py upload_works --dry-run

Duplicates of a book already in the catalogue are not inserted again.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from catalogue.upload import read_file, upload

DATA = Path("data/openlibrary")


class Command(BaseCommand):
    help = "Add works saved in data/openlibrary/ . A book already in the catalogue is skipped."

    def add_arguments(self, parser):
        parser.add_argument("files", nargs="*", type=Path, help="JSON files from author-books --save.")
        parser.add_argument("--dry-run", action="store_true", help="Show what would happen, and change nothing.")

    def handle(self, *args, **options):
        paths = options["files"] or sorted(DATA.glob("*.json"))
        if not paths:
            raise CommandError(f"No files in {DATA}/. Run make author-books save=1 first.")
        missing = [path for path in paths if not path.is_file()]
        if missing:
            raise CommandError(f"Not a file: {missing[0]}")
        dry_run = options["dry_run"]
        totals = {"added": 0, "had": 0, "duplicate": 0}
        verb = "Trying" if dry_run else "Adding"
        for path in paths:
            content = read_file(path)
            works = content.get("works") or []
            author = (content.get("author") or {}).get("name") or path.name
            self.stdout.write(f"{verb} {len(works)} works from {author} ({path})")
            counts = upload(works, dry_run=dry_run)
            for key in totals:
                totals[key] += counts[key]
            self.stdout.write(
                f"  {counts['added']} added, {counts['duplicate']} duplicates, {counts['had']} already stored"
            )
        done = "would be" if dry_run else "were"
        self.stdout.write(
            self.style.SUCCESS(
                f"{totals['added']} {done} added, {totals['duplicate']} {done} duplicates of books already "
                f"here, {totals['had']} were already stored."
            )
        )
        if totals["added"] and not dry_run:
            self.stdout.write("Covers for the new books: make covers")
