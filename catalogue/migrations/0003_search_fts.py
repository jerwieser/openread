from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("catalogue", "0002_search_indexes"),
    ]

    operations = [
        # Built-in text search. pg_trgm is not allow-listed on Azure Database for PostgreSQL.
        migrations.RunSQL(
            sql="""
                CREATE INDEX IF NOT EXISTS expressions_title_fts
                    ON expressions USING gin (to_tsvector('simple', title));
                CREATE INDEX IF NOT EXISTS authors_name_fts
                    ON authors USING gin (to_tsvector('simple', name));
                CREATE INDEX IF NOT EXISTS author_names_name_fts
                    ON author_names USING gin (to_tsvector('simple', name));
                CREATE INDEX IF NOT EXISTS editions_with_cover
                    ON editions (expression_id)
                    WHERE cover <> '' OR cover_source <> '';
                CREATE INDEX IF NOT EXISTS editions_published
                    ON editions (expression_id)
                    WHERE isbn <> '' OR publisher <> '' OR ol_edition <> '' OR year IS NOT NULL;
            """,
            reverse_sql="""
                DROP INDEX IF EXISTS expressions_title_fts;
                DROP INDEX IF EXISTS authors_name_fts;
                DROP INDEX IF EXISTS author_names_name_fts;
                DROP INDEX IF EXISTS editions_with_cover;
                DROP INDEX IF EXISTS editions_published;
            """,
        ),
    ]
