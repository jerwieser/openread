#!/usr/bin/env python
"""Idempotent, interactive superuser creation against ``--env-file``.

Readers sign in with an email address, so this asks for:

    Email
    Name
    Password (entered twice, hidden)

and creates — or converges — that account. Nothing has to be set in the
environment beforehand.

Usage:
    uv run python scripts/create_superuser.py                            # local (envs/.env.local)
    uv run python scripts/create_superuser.py --env-file envs/.env.prod  # production

One script for every environment: ``--env-file`` (see scripts/_env.py) is loaded
with ``overwrite=True`` *before* Django settings import, so the file's DB values
pick the target database. Safe to run repeatedly: it creates the account if
missing, otherwise promotes the existing one to staff/superuser and resets its
password, name, and email to match what you typed. The allauth email address is
marked verified and primary so the account can also log in through the site,
not only /admin/.
"""

import argparse
import getpass
import sys

from _env import add_env_file_arg, bootstrap_django, describe_db


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_env_file_arg(parser)
    return parser.parse_args(argv)


def _prompt(label):
    try:
        value = input(f"{label}: ").strip()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nAborted.")
    if not value:
        sys.exit(f"{label} is required.")
    return value


def _prompt_password():
    try:
        password = getpass.getpass("Password: ")
        confirm = getpass.getpass("Password (again): ")
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nAborted.")
    if not password:
        sys.exit("Password is required.")
    if password != confirm:
        sys.exit("Passwords do not match.")
    return password


def main(argv=None):
    args = parse_args(argv)
    bootstrap_django(args.env_file)

    from allauth.account.models import EmailAddress
    from django.contrib.auth import get_user_model
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    print(f"Target DB: {describe_db()}")

    raw_email = _prompt("Email")
    name = _prompt("Name")
    password = _prompt_password()

    User = get_user_model()
    email = User.objects.normalize_email(raw_email).lower()
    try:
        validate_email(email)
    except ValidationError:
        sys.exit("Enter a valid email address.")
    try:
        validate_password(password)
    except ValidationError as exc:
        sys.exit("\n".join(exc.messages))

    user = User.objects.filter(email=email).first()
    created = user is None
    if created:
        user = User.objects.create_superuser(email=email, password=password, name=name)
    else:
        user.name = name
        user.role = User.Role.ADMIN
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password(password)
        user.save()

    # allauth needs a verified, primary EmailAddress for site login under
    # mandatory verification. Admin login works without it.
    EmailAddress.objects.filter(user=user, primary=True).exclude(email=email).update(primary=False)
    EmailAddress.objects.update_or_create(
        user=user,
        email=email,
        defaults={"primary": True, "verified": True},
    )

    print(f"{'Created' if created else 'Updated'} superuser: {name} <{email}>")


if __name__ == "__main__":
    main()
