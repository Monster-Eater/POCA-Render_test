#!/usr/bin/env bash
set -euo pipefail
python manage.py migrate --noinput
python manage.py verify_encryption
# Seed only when explicitly requested; never seed real production data.
if [ "${SEED_DEMO:-0}" = "1" ]; then python manage.py seed_demo; fi
python manage.py collectstatic --noinput
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 4
