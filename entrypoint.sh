#!/bin/sh
# Container entrypoint: initialize the database on first boot, then start gunicorn.
#
#   DB_INIT=true          force a (destructive) re-initialization of the database on boot
#   ALLOW_NO_BACKUP=true  let an upgrade (or re-initialization) go on when no backup can be made
#
# With the default SQLite database, initialization runs automatically when
# instance/volumes/user_management.db does not exist yet. With MySQL (DB_ENDPOINT set),
# set DB_INIT=true once for the first boot.
set -e

cd /app

# All gunicorn workers must share one SECRET_KEY, otherwise a JWT signed by one worker
# is rejected by another. In development, generate one per container start.
if [ -z "$SECRET_KEY" ]; then
    if [ "$(echo "${IS_PRODUCTION:-false}" | tr '[:upper:]' '[:lower:]')" = "true" ]; then
        echo "ERROR: SECRET_KEY must be set when IS_PRODUCTION=true" >&2
        exit 1
    fi
    echo "WARNING: SECRET_KEY not set; generating a random one (logins reset on restart)" >&2
    SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
    export SECRET_KEY
fi

DB_FILE="instance/volumes/user_management.db"
mkdir -p instance/volumes instance/uploads instance/data

# A fresh bind mount hides the default profile picture baked into the image.
if [ ! -e instance/uploads/default/default.png ] && [ -d defaults/uploads/default ]; then
    mkdir -p instance/uploads/default
    cp defaults/uploads/default/* instance/uploads/default/
fi

if [ "$DB_INIT" = "true" ] || { [ -z "$DB_ENDPOINT" ] && [ ! -f "$DB_FILE" ]; }; then
    echo "Initializing database..."
    FORCE_YES=true python scripts/db_init.py
fi

# Bring an existing database up to this image's tables, once, before any worker starts. It keeps the data and does
# nothing when there is nothing to do; if it cannot do it safely, the container stops here and the log says why.
python scripts/db_upgrade.py

exec gunicorn main:app "$@"
