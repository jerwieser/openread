"""Turn the previous Alembic database into the Django schema without dropping its rows.

Readers' accounts stay, under the same ids. Shelves, tracks, reflections, messages
and suggestions point at those ids, so dropping ``users`` would take that data
with it. Passwords are the Argon2 hashes the old app stored, with Django's
``argon2`` prefix added so a reader can still sign in.
"""

from django.db import transaction

# Composite primary keys in the old schema. Django needs a surrogate id.
_SURROGATES = (
    ("author_names", ("author_id", "language"), "author_name_per_language"),
    ("work_authors", ("work_id", "author_id"), "work_author_once"),
    ("readings", ("user_id", "work_id"), "one_status_per_book"),
    ("owned_works", ("user_id", "work_id"), "owned_work_once"),
    ("track_translations", ("track_id", "language"), "track_translation_per_language"),
    ("track_stop_translations", ("track_id", "work_id", "language"), "track_stop_translation_once"),
    ("track_follows", ("user_id", "track_id"), "track_follow_once"),
    ("track_skips", ("user_id", "track_id", "work_id"), "track_skip_once"),
)

# Optional text that Django stores as an empty string, not NULL.
_BLANKS = (
    ("users", ("tagline", "location", "bio", "photo")),
    ("works", ("url", "difficulty")),
    ("expressions", ("title",)),
    ("editions", ("publisher", "cover", "cover_source")),
    ("tracks", ("tagline", "description", "image", "source_label", "source_url")),
    ("track_stops", ("canon_window", "note")),
    ("track_translations", ("tagline", "description")),
    ("track_skips", ("reason",)),
    ("suggestions", ("url", "note", "reason", "ol_work")),
)

_CHECKS = (
    ("users", "users_role_known", "role IN ('admin', 'member')"),
    (
        "works",
        "works_difficulty_known",
        "difficulty IN ('', 'approachable', 'challenging', 'demanding')",
    ),
    (
        "works",
        "works_source_known",
        "source IN ('catalogue', 'suggestion', 'openlibrary', 'dataset')",
    ),
    (
        "readings",
        "readings_status_known",
        "status IN ('want', 'reading', 'paused', 'finished', 'stopped')",
    ),
    (
        "readings",
        "readings_progress_percent",
        "progress IS NULL OR (progress >= 0 AND progress <= 100)",
    ),
    (
        "track_follows",
        "track_follow_state_known",
        "state IN ('saved', 'following', 'paused', 'completed')",
    ),
    (
        "track_skips",
        "track_skip_reason_known",
        "reason IN ('', 'know-it', 'no-copy', 'not-useful')",
    ),
    ("reflections", "reflections_status_known", "status IN ('draft', 'published')"),
    (
        "suggestions",
        "suggestions_status_known",
        "status IN ('pending', 'approved', 'rejected')",
    ),
    (
        "suggestions",
        "suggestions_difficulty_known",
        "difficulty IN ('approachable', 'challenging', 'demanding')",
    ),
)


def legacy_schema(connection) -> bool:
    """True when this database still has the FastAPI tables rather than Django's."""
    if not _table_exists(connection, "users"):
        return False
    return (
        _column_exists(connection, "users", "hashed_password")
        or _column_exists(connection, "users", "fields")
        or _table_exists(connection, "alembic_version")
        or (_table_exists(connection, "readings") and not _column_exists(connection, "readings", "id"))
    )


def adopt_legacy_schema(connection) -> None:
    """Reshape the existing tables. Idempotent: a second run changes nothing."""
    with transaction.atomic(using=connection.alias):
        with connection.cursor() as cursor:
            _drop_check_constraints(cursor)
            _rename_user_columns(cursor)
            _add_user_columns(cursor)
            _fill_blanks(cursor)
            _add_surrogate_keys(cursor)
            _widen_ids(cursor)
            _prefix_passwords(cursor)
            _rename_category_index(cursor)
            _add_checks(cursor)


def finish_legacy_schema(connection) -> None:
    """After Django's own tables exist: permission links, verified emails, drop Alembic."""
    if not _table_exists(connection, "users"):
        return
    with transaction.atomic(using=connection.alias):
        with connection.cursor() as cursor:
            if _table_exists(connection, "auth_group"):
                _ensure_user_m2m(cursor)
            if _table_exists(connection, "account_emailaddress") and _column_exists(
                connection, "users", "is_email_verified"
            ):
                _copy_email_addresses(cursor)
            if _table_exists(connection, "alembic_version"):
                cursor.execute("DROP TABLE alembic_version")


def _rename_user_columns(cursor) -> None:
    if _column_exists_cur(cursor, "users", "hashed_password") and not _column_exists_cur(
        cursor, "users", "password"
    ):
        cursor.execute("ALTER TABLE users RENAME COLUMN hashed_password TO password")
    if _column_exists_cur(cursor, "users", "fields") and not _column_exists_cur(cursor, "users", "study_fields"):
        cursor.execute("ALTER TABLE users RENAME COLUMN fields TO study_fields")


def _add_user_columns(cursor) -> None:
    cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login timestamptz NULL")
    cursor.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_superuser boolean NOT NULL DEFAULT false"
    )
    cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_staff boolean NOT NULL DEFAULT false")
    cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active boolean NOT NULL DEFAULT true")
    cursor.execute(
        """
        UPDATE users
        SET is_staff = true, is_superuser = true
        WHERE role = 'admin' AND is_staff = false
        """
    )


def _fill_blanks(cursor) -> None:
    for table, columns in _BLANKS:
        if not _table_exists_cur(cursor, table):
            continue
        for column in columns:
            if not _column_exists_cur(cursor, table, column):
                continue
            cursor.execute(f"UPDATE {table} SET {column} = '' WHERE {column} IS NULL")
            cursor.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET NOT NULL")
    for table, column in (("users", "languages"), ("users", "reading_languages"), ("users", "study_fields")):
        if _column_exists_cur(cursor, table, column):
            cursor.execute(f"UPDATE {table} SET {column} = '{{}}' WHERE {column} IS NULL")
    if _column_exists_cur(cursor, "users", "email"):
        cursor.execute("UPDATE users SET email = lower(email)")


def _add_surrogate_keys(cursor) -> None:
    for table, columns, unique in _SURROGATES:
        if not _table_exists_cur(cursor, table) or _column_exists_cur(cursor, table, "id"):
            continue
        cursor.execute(
            """
            SELECT conname FROM pg_constraint
            WHERE conrelid = %s::regclass AND contype = 'p'
            """,
            [table],
        )
        primary = cursor.fetchone()
        if primary:
            cursor.execute(f'ALTER TABLE {table} DROP CONSTRAINT "{primary[0]}"')
        cursor.execute(
            f"ALTER TABLE {table} ADD COLUMN id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"
        )
        joined = ", ".join(columns)
        if not _constraint_exists(cursor, unique):
            cursor.execute(f"ALTER TABLE {table} ADD CONSTRAINT {unique} UNIQUE ({joined})")


def _widen_ids(cursor) -> None:
    """Django's keys are bigint. The old ones are integer, and Postgres will not mix them."""
    cursor.execute(
        """
        SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE contype = 'f' AND connamespace = 'public'::regnamespace
        """
    )
    foreign_keys = cursor.fetchall()
    for table, name, _definition in foreign_keys:
        cursor.execute(f'ALTER TABLE {table} DROP CONSTRAINT "{name}"')

    cursor.execute(
        """
        SELECT table_name, column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND data_type = 'integer'
          AND (column_name = 'id' OR column_name LIKE %s)
        """,
        [r"%\_id"],
    )
    for table, column in cursor.fetchall():
        cursor.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE bigint")

    for table, name, definition in foreign_keys:
        if _constraint_exists(cursor, name):
            continue
        cursor.execute(f'ALTER TABLE {table} ADD CONSTRAINT "{name}" {definition}')


def _prefix_passwords(cursor) -> None:
    if not _column_exists_cur(cursor, "users", "password"):
        return
    cursor.execute("UPDATE users SET password = '!' WHERE password IS NULL OR password = ''")
    cursor.execute(
        "UPDATE users SET password = 'argon2' || password WHERE password LIKE %s",
        ["$argon2%"],
    )
    cursor.execute("ALTER TABLE users ALTER COLUMN password SET NOT NULL")


def _rename_category_index(cursor) -> None:
    cursor.execute(
        """
        SELECT 1 FROM pg_indexes
        WHERE schemaname = 'public' AND indexname = 'ix_works_categories'
        """
    )
    old = cursor.fetchone() is not None
    cursor.execute(
        """
        SELECT 1 FROM pg_indexes
        WHERE schemaname = 'public' AND indexname = 'works_categories_gin'
        """
    )
    if old and cursor.fetchone() is None:
        cursor.execute("ALTER INDEX ix_works_categories RENAME TO works_categories_gin")


def _add_checks(cursor) -> None:
    for table, name, expression in _CHECKS:
        if not _table_exists_cur(cursor, table) or _constraint_exists(cursor, name):
            continue
        cursor.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({expression})")


def _drop_check_constraints(cursor) -> None:
    cursor.execute(
        """
        SELECT conrelid::regclass::text, conname
        FROM pg_constraint
        WHERE contype = 'c' AND connamespace = 'public'::regnamespace
        """
    )
    for table, name in cursor.fetchall():
        cursor.execute(f'ALTER TABLE {table} DROP CONSTRAINT "{name}"')


def _ensure_user_m2m(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users_groups (
            id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            user_id bigint NOT NULL,
            group_id integer NOT NULL,
            CONSTRAINT users_groups_user_id_group_id_uniq UNIQUE (user_id, group_id),
            CONSTRAINT users_groups_user_id_fk FOREIGN KEY (user_id)
                REFERENCES users (id) DEFERRABLE INITIALLY DEFERRED,
            CONSTRAINT users_groups_group_id_fk FOREIGN KEY (group_id)
                REFERENCES auth_group (id) DEFERRABLE INITIALLY DEFERRED
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users_user_permissions (
            id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            user_id bigint NOT NULL,
            permission_id integer NOT NULL,
            CONSTRAINT users_user_permissions_user_id_permission_id_uniq UNIQUE (user_id, permission_id),
            CONSTRAINT users_user_permissions_user_id_fk FOREIGN KEY (user_id)
                REFERENCES users (id) DEFERRABLE INITIALLY DEFERRED,
            CONSTRAINT users_user_permissions_permission_id_fk FOREIGN KEY (permission_id)
                REFERENCES auth_permission (id) DEFERRABLE INITIALLY DEFERRED
        )
        """
    )


def _copy_email_addresses(cursor) -> None:
    cursor.execute(
        """
        INSERT INTO account_emailaddress (email, verified, "primary", user_id)
        SELECT lower(users.email), COALESCE(users.is_email_verified, false), true, users.id
        FROM users
        WHERE NOT EXISTS (
            SELECT 1 FROM account_emailaddress existing
            WHERE existing.user_id = users.id
        )
        """
    )
    cursor.execute("ALTER TABLE users DROP COLUMN is_email_verified")


def _table_exists(connection, table: str) -> bool:
    with connection.cursor() as cursor:
        return _table_exists_cur(cursor, table)


def _column_exists(connection, table: str, column: str) -> bool:
    with connection.cursor() as cursor:
        return _column_exists_cur(cursor, table, column)


def _table_exists_cur(cursor, table: str) -> bool:
    cursor.execute("SELECT to_regclass(%s) IS NOT NULL", [f"public.{table}"])
    return bool(cursor.fetchone()[0])


def _column_exists_cur(cursor, table: str, column: str) -> bool:
    cursor.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s AND column_name = %s
        """,
        [table, column],
    )
    return cursor.fetchone() is not None


def _constraint_exists(cursor, name: str) -> bool:
    cursor.execute(
        """
        SELECT 1 FROM pg_constraint
        WHERE conname = %s AND connamespace = 'public'::regnamespace
        """,
        [name],
    )
    return cursor.fetchone() is not None
