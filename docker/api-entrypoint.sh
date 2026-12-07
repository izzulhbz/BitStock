#!/bin/sh
# Start-up for the API container: bring the database schema up to date, collect the admin's static
# files for Nginx, then hand over to Gunicorn.
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput --verbosity 0

# One worker process with threads: the rate-limit counts live in this process's memory, so a single
# process keeps them in one place (see CACHES in config/settings.py).
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 1 \
    --threads 4 \
    --timeout 60 \
    --access-logfile -
