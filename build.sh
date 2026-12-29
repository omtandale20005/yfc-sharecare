#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python compile_locales.py
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py seed_categories
