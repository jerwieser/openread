#!/usr/bin/env python
"""Collect static files for the environment named by ``--env-file``.

``envs/.env.prod`` sets ``ENVIRONMENT=production`` and
``AZURE_STORAGE_CONTAINER_STATIC``, so Django's ``staticfiles`` storage is the
Azure backend and collected files are uploaded to that container. Locally
(``envs/.env.local``) they are written to ``./staticfiles``.

Usage:
    uv run python scripts/collect_static.py                                 # local
    uv run python scripts/collect_static.py --env-file envs/.env.prod       # production
"""

import argparse

from _env import add_env_file_arg, bootstrap_django


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_env_file_arg(parser)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    bootstrap_django(args.env_file)

    from django.conf import settings
    from django.core.management import call_command

    storage = settings.STORAGES["staticfiles"]["BACKEND"]
    print(f"collectstatic via {storage} ...")
    call_command("collectstatic", interactive=False)
    print("collectstatic complete.")


if __name__ == "__main__":
    main()
