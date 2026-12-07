#!/bin/sh
# Production start: migrate, collect static files, serve.
set -eu

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings.production}"

echo "==> migrations"
python manage.py migrate --noinput

echo "==> static files"
python manage.py collectstatic --noinput

echo "==> gunicorn"
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${WEB_CONCURRENCY:-2}" \
    --forwarded-allow-ips="*" \
    --access-logfile - \
    --error-logfile -
