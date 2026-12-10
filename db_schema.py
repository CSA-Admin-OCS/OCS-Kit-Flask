"""Database versions: bringing an existing database up to the code's tables without losing its data.

The history of the tables is in migrations/, and a database records the last migration applied to it (in its
alembic_version table). upgrade() acts on what it finds:

    empty         nothing: scripts/db_init.py does first-time setup
    unversioned   made before versions were recorded: checks it, creates missing tables, records the first version,
                  then continues as 'behind'. Refused if a needed column is missing or an extra one would block inserts
    behind        backs up, then applies the pending migrations
    current       nothing
    newer         refused: an older release is running on this database

A migration that fails leaves a marker file next to the backups, and nothing is upgraded again until a person has
restored and removed it. So a container that keeps restarting cannot run a half-applied migration again, or bury
the good backup under later ones. There are no downgrades: restore the backup.

Used by scripts/db_upgrade.py (the command), scripts/db_init.py (records the version after a rebuild) and main.py
(warns at start when the database is behind).
"""
import os
import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory

ROOT = os.path.dirname(os.path.abspath(__file__))
MIGRATIONS = os.path.join(ROOT, 'migrations')
BACKUP_DIR = os.path.join(ROOT, 'instance', 'backups')
FAILED_MARKER = 'UPGRADE_FAILED'
BASELINE = '0001'   # the first recorded version: the tables every earlier database was made with

# main.py creates these (empty) when it is imported, so on their own they do not mean there is data
SELF_CREATED = ('feature_override', 'feature_audit', 'kit_setting', 'permission_override', 'permission_audit',
                'cors_setting', 'cors_audit', 'role_setting', 'role_audit',
                'brand_setting', 'calendar_events', 'usage_events', 'resumes')

EMPTY, UNVERSIONED, BEHIND, CURRENT, NEWER = 'empty', 'unversioned', 'behind', 'current', 'newer'


class Refused(Exception):
    """The upgrade will not go on; the message says why and what to do."""


# --- Alembic -----------------------------------------------------------------------------------------------------

def config(connection=None, metadata=None, directory=MIGRATIONS):
    cfg = Config()
    cfg.set_main_option('script_location', directory)
    cfg.attributes.update(connection=connection, metadata=metadata)
    return cfg


def head(directory=MIGRATIONS):
    return ScriptDirectory.from_config(config(directory=directory)).get_current_head()


def recorded(engine):
    """The version the database says it is at, or None."""
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def _migrate(engine, revision, directory):
    with engine.connect() as connection:
        command.upgrade(config(connection, directory=directory), revision)
        connection.commit()


def _baseline_columns(directory):
    """{table: set of column names} as the first version has them."""
    engine = sa.create_engine('sqlite://')
    with engine.connect() as connection:
        command.upgrade(config(connection, directory=directory), BASELINE)
        inspector = sa.inspect(connection)
        return {table: {column['name'] for column in inspector.get_columns(table)}
                for table in inspector.get_table_names() if table != 'alembic_version'}


# --- looking -----------------------------------------------------------------------------------------------------

def state(engine, directory=MIGRATIONS):
    version = recorded(engine)
    if version is None:
        ours = set(_baseline_columns(directory)) - set(SELF_CREATED)
        return UNVERSIONED if ours & set(sa.inspect(engine).get_table_names()) else EMPTY
    script = ScriptDirectory.from_config(config(directory=directory))
    if version not in {revision.revision for revision in script.walk_revisions()}:
        return NEWER
    return CURRENT if version == script.get_current_head() else BEHIND


def adoption_check(engine, directory=MIGRATIONS):
    """(problems, notes) about recording an unversioned database as the first version. Whole tables that are
    missing are fine, they get created; extra tables are none of our business."""
    problems, notes = [], []
    inspector = sa.inspect(engine)
    existing = set(inspector.get_table_names())
    for table, wanted in sorted(_baseline_columns(directory).items()):
        if table not in existing:
            continue
        have = {column['name']: column for column in inspector.get_columns(table)}
        problems += [f'{table}.{name} is missing' for name in sorted(wanted - set(have))]
        for name in sorted(set(have) - wanted):
            if not have[name]['nullable'] and have[name].get('default') is None:
                problems.append(f'{table}.{name} is not used by this version but requires a value, '
                                'so new rows could not be saved')
            else:
                notes.append(f'{table}.{name} is not used by this version; it is kept')
    return problems, notes


def missing(engine, metadata):
    """The tables and columns the models have that the database lacks, as 'table' or 'table.column'."""
    inspector = sa.inspect(engine)
    existing = set(inspector.get_table_names())
    found = []
    for name, table in sorted(metadata.tables.items()):
        if name not in existing:
            found.append(name)
            continue
        have = {column['name'] for column in inspector.get_columns(name)}
        found += [f'{name}.{column.name}' for column in table.columns if column.name not in have]
    return found


def outdated(engine, metadata, directory=MIGRATIONS):
    """Whether the database is too old for this code to serve requests: migrations are pending, or, for one with no
    recorded version, something the models need is missing. A complete database without a version (built straight from
    the models) is not outdated, and neither is an empty one, which scripts/db_init.py has yet to set up."""
    found = state(engine, directory)
    if found == BEHIND:
        return True
    return found == UNVERSIONED and bool(missing(engine, metadata))


def warning(engine, directory=MIGRATIONS):
    """What to tell someone starting the app on this database, or None."""
    found = state(engine, directory)
    if found in (UNVERSIONED, BEHIND):
        return 'The database is behind this code. Run: python scripts/db_upgrade.py'
    if found == NEWER:
        return 'The database was upgraded by a newer release than this one. Run that release instead.'
    return None


# --- backing up --------------------------------------------------------------------------------------------------

def backup_mysql(url, backup_dir=BACKUP_DIR):
    """mysqldump the database. Returns the dump path, or None if the dump could not be taken."""
    if shutil.which('mysqldump') is None:
        print("ERROR: mysqldump not found on PATH; cannot back up MySQL.")
        return None
    os.makedirs(backup_dir, exist_ok=True)
    dump_path = os.path.join(backup_dir, f"{url.database}_{datetime.now():%Y%m%d_%H%M%S}.sql")
    cmd = ['mysqldump', f'--host={url.host}', f'--port={url.port or 3306}', f'--user={url.username}',
           '--single-transaction', '--routines', '--triggers', url.database]
    env = dict(os.environ, MYSQL_PWD=url.password or '')
    print(f"Backing up MySQL database to {dump_path} ...")
    with open(dump_path, 'w') as out:
        result = subprocess.run(cmd, stdout=out, stderr=subprocess.PIPE, env=env)
    if result.returncode != 0:
        print(f"ERROR: mysqldump failed: {result.stderr.decode(errors='replace').strip()[:400]}")
        os.remove(dump_path)
        return None
    print(f"MySQL database backed up to {dump_path} ({os.path.getsize(dump_path)} bytes)")
    print(f"Roll back with: mysql -h {url.host} -u {url.username} -p {url.database} < {dump_path}")
    return dump_path


def backup(engine, backup_dir=BACKUP_DIR):
    """A copy of the database from before the upgrade. Returns (path, how to restore it), or None."""
    url = engine.url
    if url.get_backend_name() == 'sqlite':
        if not url.database or not os.path.isfile(url.database):
            return None
        os.makedirs(backup_dir, exist_ok=True)
        path = os.path.join(backup_dir, f'pre-upgrade-{datetime.now():%Y%m%d_%H%M%S_%f}.db')
        with closing(sqlite3.connect(url.database)) as source, closing(sqlite3.connect(path)) as copy:
            source.backup(copy)   # consistent even while the file is in use
        return path, f'stop the backend, then copy {path} over {url.database}'
    path = backup_mysql(url, backup_dir)
    if path is None:
        return None
    return path, f'mysql -h {url.host} -u {url.username} -p {url.database} < {path}'


# --- changing ----------------------------------------------------------------------------------------------------

def upgrade(engine, directory=MIGRATIONS, backup_dir=BACKUP_DIR, allow_no_backup=False, say=print):
    """Bring the database up to the code (see the table at the top). Returns the state it was found in.
    Raises Refused when it cannot do so safely."""
    marker = os.path.join(backup_dir, FAILED_MARKER)
    if os.path.exists(marker):
        with open(marker) as file:
            raise Refused(f'An earlier upgrade failed and has not been cleared.\n{file.read().strip()}\n'
                          f'After restoring, delete {marker} and upgrade again.')
    found = state(engine, directory)
    if found == EMPTY:
        say('The database is empty, so there is nothing to upgrade. python scripts/db_init.py sets it up.')
        return found
    if found == NEWER:
        raise Refused(f'The database is at version {recorded(engine)}, which this release does not know. '
                      'It was upgraded by a newer release: run that release, or restore a backup from before it.')
    if found == UNVERSIONED:
        problems, notes = adoption_check(engine, directory)
        if problems:
            raise Refused('This database does not match what the backend expects, so nothing was changed:\n  - '
                          + '\n  - '.join(problems))
        for note in notes:
            say(f'Note: {note}.')
        _migrate(engine, BASELINE, directory)   # creates only the missing tables
        say(f'Recorded this database as version {BASELINE}. No existing data was changed.')
    start, target = recorded(engine), head(directory)
    if start == target:
        say(f'The database is up to date (version {target}).')
        return found

    saved = backup(engine, backup_dir)
    if saved is None and not allow_no_backup:
        raise Refused(f'Version {start} to {target} needs a backup first, and none could be made. Take your own '
                      '(for a managed database, a snapshot), then set ALLOW_NO_BACKUP=true for this one upgrade.')
    restore = f'Restore with: {saved[1]}' if saved else 'Restore the backup you took before upgrading.'
    if saved:
        say(f'Backed up to {saved[0]}')
    say(f'Upgrading from version {start} to {target} ...')
    try:
        _migrate(engine, 'head', directory)
    except Exception as error:
        message = (f'The upgrade from version {start} to {target} failed on {datetime.now():%Y-%m-%d %H:%M}: '
                   f'{type(error).__name__}: {str(error).splitlines()[0][:300]}\n{restore}')
        os.makedirs(backup_dir, exist_ok=True)
        with open(marker, 'w') as file:
            file.write(message + '\n')
        raise Refused(message) from error
    say(f'The database is now at version {target}.')
    return found


def stamp(engine, directory=MIGRATIONS, backup_dir=BACKUP_DIR):
    """Record that the tables were just built from the current models (after a rebuild)."""
    with engine.connect() as connection:
        command.stamp(config(connection, directory=directory), 'head', purge=True)
        connection.commit()
    marker = os.path.join(backup_dir, FAILED_MARKER)
    if os.path.exists(marker):
        os.remove(marker)   # the half-upgraded tables are gone


def new_migration(message, metadata, directory=MIGRATIONS):
    """Write the next migration: the difference between what the migrations build and what the models say.
    It compares against a scratch database, so the state of your own database does not matter."""
    engine = sa.create_engine('sqlite://')
    with engine.connect() as connection:
        cfg = config(connection, metadata, directory)
        command.upgrade(cfg, 'head')
        number = f'{int(head(directory)) + 1:04d}'
        return command.revision(cfg, message, autogenerate=True, rev_id=number).path
