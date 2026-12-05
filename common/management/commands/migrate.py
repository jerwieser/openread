"""Migrate, and stop when the database still belongs to the previous stack.

The FastAPI app created ``users`` (and the rest) through Alembic. Django uses
the same names for a different schema, so applying the initial migration
fails with ``relation "users" already exists`` and the web container exits.
"""

from django.core.management.base import CommandError
from django.core.management.commands.migrate import Command as MigrateCommand
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.utils import OperationalError, ProgrammingError


def previous_openread_schema(connection) -> bool:
    """True when this database has the Alembic schema and Django has not migrated it."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                to_regclass('public.alembic_version') IS NOT NULL
                OR EXISTS (
                    SELECT 1
                    FROM pg_indexes
                    WHERE schemaname = 'public' AND indexname = 'ix_users_email'
                ),
                to_regclass('public.django_migrations') IS NOT NULL
            """
        )
        previous, django_migrations = cursor.fetchone()
    return bool(previous) and not bool(django_migrations)


class Command(MigrateCommand):
    def handle(self, *args, **options):
        database = options.get("database") or DEFAULT_DB_ALIAS
        connection = connections[database]
        try:
            connection.ensure_connection()
            legacy = previous_openread_schema(connection)
        except (OperationalError, ProgrammingError):
            legacy = False
        if legacy:
            raise CommandError(
                "This database still has the previous OpenRead tables (Alembic). "
                "Django uses a new schema and will not reuse them, so migrate stops "
                "and the web container never starts.\n\n"
                "Wipe the local database and start again:\n\n"
                "    make reset-db\n"
                "    make seed\n\n"
                "The site is then at http://localhost:8000."
            )
        return super().handle(*args, **options)
