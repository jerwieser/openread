from django.core.management.base import BaseCommand

from catalogue.complete import fill


class Command(BaseCommand):
    help = "Fill in the titles in other languages and the editions the catalogue doesn't have yet."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, help="Only the first N works of each.")

    def handle(self, *args, **options):
        fill(limit=options["limit"], write=self.stdout.write)
