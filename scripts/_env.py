"""Shared helpers for the standalone operational scripts in this directory.

Env files live in ``<project root>/envs/`` (``envs/.env.local`` for local,
``envs/.env.prod`` for production). Every script targets whichever database
and storage backend the chosen file points at, selected with ``--env-file``
(default ``envs/.env.local``). The file is loaded with ``overwrite=True``
*before* Django settings are imported, so its values win over anything already
exported in the shell.

``config.settings.base`` later reads ``envs/.env.local`` without overwriting,
so a production file loaded here is not replaced by the local one.
``ENVIRONMENT`` picks the settings module: ``production`` loads
``config.settings.production``, anything else loads ``config.settings.local``.

These are standalone scripts (not ``manage.py`` commands) so one invocation
can bootstrap an arbitrary env file before Django settings are imported.
"""

import os
import sys
from pathlib import Path

import environ

# Project root (this file lives in <root>/scripts/).
BASE_DIR = Path(__file__).resolve().parent.parent


def add_env_file_arg(parser, default: str = "envs/.env.local") -> None:
    """Add the standard ``--env-file`` option to an argparse parser.

    Relative paths are resolved against the project root, so ``envs/.env.local``
    and ``envs/.env.prod`` work from any working directory.
    """
    parser.add_argument(
        "--env-file",
        default=default,
        help=f"Env file with the target credentials (default: {default}).",
    )


# Connection coordinates the runtime owns when it sets them. docker-compose
# overrides POSTGRES_HOST=db so the app container reaches the db service, while
# the env file carries the host-facing value (localhost). Preserving these when
# already exported lets one env file work whether a script runs inside the
# container (compose's value wins) or on the host (an explicit override wins),
# without losing overwrite=True for everything else.
_RUNTIME_OWNED = ("POSTGRES_HOST", "POSTGRES_PORT")


def load_env(env_file: str) -> Path:
    """Load ``env_file`` into ``os.environ`` (overwrite=True). Returns its path.

    ``_RUNTIME_OWNED`` keys already present in the environment are preserved, so
    the file's container-internal coordinates don't clobber what the runtime
    (docker-compose) or an explicit host-side override has set."""
    env_path = (BASE_DIR / env_file) if not os.path.isabs(env_file) else Path(env_file)
    if not env_path.exists():
        sys.exit(f"Env file not found: {env_path}")
    preserved = {key: os.environ[key] for key in _RUNTIME_OWNED if key in os.environ}
    environ.Env.read_env(env_path, overwrite=True)
    os.environ.update(preserved)
    return env_path


def settings_module_for(environment: str) -> str:
    if environment == "production":
        return "config.settings.production"
    return "config.settings.local"


def bootstrap_django(env_file: str) -> Path:
    """Load ``env_file`` then configure Django against it. Returns the env path."""
    env_path = load_env(env_file)

    # Make the project root importable (these scripts live in scripts/).
    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    os.environ["DJANGO_SETTINGS_MODULE"] = settings_module_for(os.environ.get("ENVIRONMENT", "local"))

    import django

    django.setup()
    return env_path


def describe_db() -> str:
    """Return a one-line description of the configured default database."""
    from django.conf import settings

    db = settings.DATABASES["default"]
    return f"{db['NAME']} @ {db['HOST']}:{db['PORT']} (user {db['USER']})"
