#!/usr/bin/env python
"""Apply database migrations to the database named by ``--env-file``.

Usage:
    uv run python scripts/migrate.py                                 # local (envs/.env.local)
    uv run python scripts/migrate.py --env-file envs/.env.prod       # production
    uv run python scripts/migrate.py --makemigrations                # makemigrations first (local dev)
"""

import argparse

from _env import add_env_file_arg, bootstrap_django, describe_db


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_env_file_arg(parser)
    parser.add_argument(
        "--makemigrations",
        action="store_true",
        help="Run makemigrations before migrate (typically only for local dev).",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    bootstrap_django(args.env_file)

    from django.core.management import call_command

    print(f"Target DB: {describe_db()}")

    if args.makemigrations:
        print("makemigrations ...")
        call_command("makemigrations", interactive=False)

    print("migrate ...")
    call_command("migrate", interactive=False)
    print("Migration complete.")


if __name__ == "__main__":
    main()
