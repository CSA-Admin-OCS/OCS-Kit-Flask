#!/usr/bin/env python3
"""Bring the database up to this code's tables, keeping its data. See db_schema.py for exactly what it does.

    python scripts/db_upgrade.py                  upgrade (backs up first when there is something to apply)
    python scripts/db_upgrade.py status           say where the database stands; changes no data
    python scripts/db_upgrade.py new "message"    for developers: write the migration for a change to the models

Docker runs the upgrade at every start, before the server. ALLOW_NO_BACKUP=true lets it go on when no backup can
be made (take your own first).
"""
import os
import sys

from sqlalchemy.exc import OperationalError

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from __init__ import app, db
app.config['SKIP_DATABASE_VERSION_CHECK'] = True   # main.py: do not warn that it is behind while we are fixing that
import db_schema
import main as _routes_and_models  # noqa: F401 (loads every model, so `new` sees every table)


def main(arguments):
    action = arguments[0] if arguments else 'upgrade'
    with app.app_context():
        try:
            return run(action, arguments)
        except OperationalError as error:   # unreachable, no such database, no permission: the reason, not a traceback
            reason = str(error.orig).splitlines()[0]
            print(f'\nUPGRADE REFUSED: the database could not be used: {reason}', file=sys.stderr)
            return 1


def run(action, arguments):
    if action == 'upgrade' and len(arguments) <= 1:
        try:
            db_schema.upgrade(db.engine, allow_no_backup=os.getenv('ALLOW_NO_BACKUP') == 'true')
        except db_schema.Refused as refusal:
            print(f'\nUPGRADE REFUSED: {refusal}', file=sys.stderr)
            return 1
    elif action == 'status' and len(arguments) == 1:
        print(f'Database: {db_schema.state(db.engine)} (version {db_schema.recorded(db.engine) or "not recorded"}); '
              f'this code is at version {db_schema.head()}.')
    elif action == 'new' and len(arguments) == 2:
        path = db_schema.new_migration(arguments[1], db.metadata)
        print(f'Wrote {path}\nRead it before committing: a renamed column looks like one dropped and one added, '
              'which would lose its data.')
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
