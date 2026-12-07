"""The production database already has the FastAPI tables. Migrate must keep them."""

import psycopg
import pytest
from django.conf import settings
from django.core.management import call_command
from django.db import connections

pytestmark = pytest.mark.django_db

LEGACY_DB = "openread_legacy_test"
PASSWORD = "OpenRead-test-pass-91"


def test_migrate_keeps_the_existing_catalogue(django_db_blocker):
    from argon2 import PasswordHasher

    params = settings.DATABASES["default"]
    admin = psycopg.connect(
        host=params["HOST"],
        port=params["PORT"],
        user=params["USER"],
        password=params["PASSWORD"],
        dbname="postgres",
        autocommit=True,
    )
    admin.execute(f'DROP DATABASE IF EXISTS "{LEGACY_DB}"')
    admin.execute(f'CREATE DATABASE "{LEGACY_DB}" OWNER {params["USER"]}')
    admin.close()

    hashed = PasswordHasher().hash(PASSWORD)
    with psycopg.connect(
        host=params["HOST"],
        port=params["PORT"],
        user=params["USER"],
        password=params["PASSWORD"],
        dbname=LEGACY_DB,
        autocommit=True,
    ) as raw:
        for statement in _LEGACY_SQL.split(";"):
            statement = statement.strip()
            if not statement:
                continue
            if "%(password)s" in statement:
                raw.execute(statement, {"password": hashed})
            else:
                raw.execute(statement)

    alias = "legacy"
    settings.DATABASES[alias] = {**params, "NAME": LEGACY_DB}
    connections.databases[alias] = settings.DATABASES[alias]
    try:
        with django_db_blocker.unblock():
            call_command("migrate", database=alias, interactive=False, verbosity=0)

        from allauth.account.models import EmailAddress

        from accounts.models import User
        from bookshelf.models import OwnedWork, Reading
        from catalogue.models import AuthorName, Edition, Work
        from messaging.models import Message
        from reflections.models import Reflection
        from suggestions.models import Suggestion
        from tracks.models import Track, TrackFollow

        reader = User.objects.using(alias).get(email="ada@example.com")
        assert reader.check_password(PASSWORD)
        assert reader.is_staff
        assert reader.study_fields == ["novels"]
        assert EmailAddress.objects.using(alias).get(user=reader).verified

        work = Work.objects.using(alias).get(slug="war-and-peace")
        assert work.url.startswith("https://example.test/")
        assert len(work.url) > 200
        assert work.categories == ["classics"]
        assert AuthorName.objects.using(alias).get(author__slug="leo-tolstoy").name == "Лев Толстой"
        assert Edition.objects.using(alias).get(isbn="9780140447934").cover == "book_covers/war.jpg"
        assert Reading.objects.using(alias).get(user=reader, work=work).status == Reading.Status.READING
        assert OwnedWork.objects.using(alias).filter(user=reader, work=work).exists()
        assert Track.objects.using(alias).get(slug="into-the-russian-novel").stops.count() == 1
        assert TrackFollow.objects.using(alias).get(user=reader).state == TrackFollow.State.FOLLOWING
        assert Message.objects.using(alias).get(recipient=reader).sender_id is None
        assert Reflection.objects.using(alias).get(slug="on-war").title == "On war"
        suggestion = Suggestion.objects.using(alias).get(title="A lost novel")
        assert suggestion.work_id == work.id
        with connections[alias].cursor() as cursor:
            cursor.execute("SELECT to_regclass('public.alembic_version')")
            assert cursor.fetchone()[0] is None
    finally:
        connections[alias].close()
        connections.databases.pop(alias, None)
        admin = psycopg.connect(
            host=params["HOST"],
            port=params["PORT"],
            user=params["USER"],
            password=params["PASSWORD"],
            dbname="postgres",
            autocommit=True,
        )
        admin.execute(f'DROP DATABASE IF EXISTS "{LEGACY_DB}"')
        admin.close()


_LEGACY_SQL = """
CREATE TABLE alembic_version (version_num varchar(32) NOT NULL);
INSERT INTO alembic_version VALUES ('a1c4e8b07d22');

CREATE TABLE users (
    id serial PRIMARY KEY,
    handle varchar(60) NOT NULL UNIQUE,
    email varchar(255) NOT NULL UNIQUE,
    name varchar(100) NOT NULL,
    hashed_password varchar(255),
    is_email_verified boolean NOT NULL DEFAULT false,
    role varchar(20) NOT NULL DEFAULT 'member',
    tagline varchar(100) NOT NULL DEFAULT '',
    location varchar(100) NOT NULL DEFAULT '',
    bio text NOT NULL DEFAULT '',
    languages varchar(100)[] NOT NULL DEFAULT '{}',
    fields varchar(100)[] NOT NULL DEFAULT '{}',
    photo text,
    site_language varchar(20) NOT NULL DEFAULT 'en',
    reading_languages varchar(100)[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO users (handle, email, name, hashed_password, is_email_verified, role, fields)
VALUES ('ada-lovelace', 'Ada@Example.com', 'Ada Lovelace', %(password)s, true, 'admin', ARRAY['novels']);

CREATE TABLE authors (
    id serial PRIMARY KEY,
    slug varchar(200) NOT NULL UNIQUE,
    name varchar(200) NOT NULL,
    wikidata varchar(20) UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO authors (slug, name) VALUES ('leo-tolstoy', 'Leo Tolstoy');

CREATE TABLE author_names (
    author_id integer NOT NULL REFERENCES authors(id) ON DELETE CASCADE,
    language varchar(20) NOT NULL,
    name varchar(200) NOT NULL,
    PRIMARY KEY (author_id, language)
);
INSERT INTO author_names VALUES (1, 'ru', 'Лев Толстой');

CREATE TABLE works (
    id serial PRIMARY KEY,
    slug varchar(200) NOT NULL UNIQUE,
    year integer,
    is_year_approximate boolean NOT NULL DEFAULT false,
    url text,
    difficulty varchar(20),
    is_curated boolean NOT NULL DEFAULT false,
    source varchar(20) NOT NULL DEFAULT 'catalogue',
    ol_work varchar(20) UNIQUE,
    other_ol_works varchar(100)[] NOT NULL DEFAULT '{}',
    wikidata varchar(20) UNIQUE,
    categories varchar(100)[] NOT NULL DEFAULT '{}',
    identified_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_works_difficulty CHECK (difficulty IN ('approachable', 'challenging', 'demanding'))
);
INSERT INTO works (slug, year, url, difficulty, is_curated, categories)
VALUES (
    'war-and-peace',
    1869,
    'https://example.test/' || repeat('a', 240),
    'demanding',
    true,
    ARRAY['classics']
);
CREATE INDEX ix_works_categories ON works USING gin (categories);

CREATE TABLE work_authors (
    work_id integer NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    author_id integer NOT NULL REFERENCES authors(id) ON DELETE CASCADE,
    position integer NOT NULL DEFAULT 0,
    PRIMARY KEY (work_id, author_id)
);
INSERT INTO work_authors VALUES (1, 1, 0);

CREATE TABLE expressions (
    id serial PRIMARY KEY,
    work_id integer NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    language varchar(20) NOT NULL,
    title varchar(500),
    is_original boolean NOT NULL DEFAULT false,
    year integer,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (work_id, language)
);
INSERT INTO expressions (work_id, language, title, is_original) VALUES (1, 'en', 'War and Peace', true);

CREATE TABLE editions (
    id serial PRIMARY KEY,
    expression_id integer NOT NULL REFERENCES expressions(id) ON DELETE CASCADE,
    isbn varchar(13) UNIQUE,
    ol_edition varchar(20) UNIQUE,
    publisher varchar(300),
    year integer,
    cover varchar(200),
    cover_source text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO editions (expression_id, isbn, publisher, year, cover)
VALUES (1, '9780140447934', 'Penguin', 2007, 'book_covers/war.jpg');

CREATE TABLE tracks (
    id serial PRIMARY KEY,
    slug varchar(120) NOT NULL UNIQUE,
    owner_id integer REFERENCES users(id) ON DELETE CASCADE,
    title varchar(120) NOT NULL,
    tagline varchar(200),
    description text NOT NULL DEFAULT '',
    tags varchar(100)[] NOT NULL DEFAULT '{}',
    image text,
    source_label varchar(200),
    source_url text,
    position integer NOT NULL DEFAULT 0,
    retired_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO tracks (slug, title, description)
VALUES ('into-the-russian-novel', 'Into the Russian novel', 'Four books.');

CREATE TABLE track_stops (
    id serial PRIMARY KEY,
    track_id integer NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    position integer NOT NULL,
    work_id integer NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    canon_window varchar(200),
    note text,
    UNIQUE (track_id, position)
);
INSERT INTO track_stops (track_id, position, work_id) VALUES (1, 0, 1);

CREATE TABLE track_translations (
    track_id integer NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    language varchar(20) NOT NULL,
    title varchar(120) NOT NULL,
    tagline varchar(200),
    description text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (track_id, language)
);

CREATE TABLE track_stop_translations (
    track_id integer NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    work_id integer NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    language varchar(20) NOT NULL,
    note text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (track_id, work_id, language)
);

CREATE TABLE readings (
    user_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    work_id integer NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    status varchar(10) NOT NULL,
    started_on date,
    finished_on date,
    progress integer,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, work_id),
    CONSTRAINT progress_percent CHECK (progress BETWEEN 0 AND 100)
);
INSERT INTO readings (user_id, work_id, status, progress) VALUES (1, 1, 'reading', 10);

CREATE TABLE owned_works (
    user_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    work_id integer NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, work_id)
);
INSERT INTO owned_works VALUES (1, 1, now());

CREATE TABLE track_follows (
    user_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    track_id integer NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    state varchar(10) NOT NULL,
    started_at timestamptz,
    paused_at timestamptz,
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, track_id)
);
INSERT INTO track_follows (user_id, track_id, state) VALUES (1, 1, 'following');

CREATE TABLE track_skips (
    user_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    track_id integer NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    work_id integer NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    reason varchar(20),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, track_id, work_id)
);

CREATE TABLE reflections (
    id serial PRIMARY KEY,
    slug varchar(120) NOT NULL UNIQUE,
    user_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    work_id integer NOT NULL REFERENCES works(id) ON DELETE CASCADE,
    title varchar(200) NOT NULL,
    body text NOT NULL,
    status varchar(20) NOT NULL DEFAULT 'draft',
    written_on date,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO reflections (slug, user_id, work_id, title, body, status)
VALUES ('on-war', 1, 1, 'On war', 'A long book.', 'published');

CREATE TABLE messages (
    id serial PRIMARY KEY,
    sender_id integer REFERENCES users(id) ON DELETE CASCADE,
    recipient_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    body text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    read_at timestamptz
);
INSERT INTO messages (sender_id, recipient_id, body) VALUES (NULL, 1, 'Welcome.');

CREATE TABLE suggestions (
    id serial PRIMARY KEY,
    user_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title varchar(300) NOT NULL,
    author varchar(200) NOT NULL,
    year integer,
    url text,
    cover text,
    note text NOT NULL DEFAULT '',
    difficulty varchar(20) NOT NULL DEFAULT 'challenging',
    status varchar(20) NOT NULL DEFAULT 'pending',
    reason text,
    work_id integer REFERENCES works(id) ON DELETE SET NULL,
    ol_work varchar(20),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz
);
INSERT INTO suggestions (user_id, title, author, status, work_id, decided_at)
VALUES (1, 'A lost novel', 'Ada Lovelace', 'approved', 1, now());
"""
