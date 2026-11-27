#!/bin/sh
set -e

echo "=== Govt. Islamia Graduate College Fee System Container Starting ==="

# Wait for PostgreSQL if DB_HOST is configured
if [ "$DB_ENGINE" = "postgresql" ] || [ -n "$DATABASE_URL" ]; then
    echo "Waiting for database connection..."
    python -c "
import os, time, sys, urllib.parse
db_url = os.environ.get('DATABASE_URL', '')
if db_url.startswith('postgres'):
    url = urllib.parse.urlparse(db_url)
    host = url.hostname
    port = url.port or 5432
else:
    host = os.environ.get('DB_HOST', 'localhost')
    port = int(os.environ.get('DB_PORT', 5432))

import socket
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
for i in range(30):
    try:
        s.connect((host, port))
        s.close()
        print('Database is ready!')
        sys.exit(0)
    except Exception:
        time.sleep(1)
print('Database timed out, continuing anyway...')
"
fi

# Run database migrations
echo "Applying database migrations..."
python manage.py migrate --noinput

# Collect static files
echo "Collecting static assets..."
python manage.py collectstatic --noinput

# Seed database with initial college data if flag is set
if [ "$SEED_DATABASE" = "true" ] || [ "$SEED_DATABASE" = "1" ]; then
    echo "Seeding initial college roles, programs, terms, and prototype data..."
    python manage.py seed_data || true
fi

echo "=== Starting Gunicorn WSGI Server ==="
exec "$@"
