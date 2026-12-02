"""Upgrading a database without losing it (db_schema.py, scripts/db_upgrade.py, migrations/)."""
import os
import shutil
import subprocess
import sys

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory

import db_schema

ROOT = db_schema.ROOT


@pytest.fixture
def migrations(tmp_path):
    """A copy of the migrations holding only the first version, so these tests keep working as real ones are added."""
    folder = tmp_path / 'migrations'
    shutil.copytree(db_schema.MIGRATIONS, folder, ignore=shutil.ignore_patterns('__pycache__'))
    for path in (folder / 'versions').glob('*.py'):
        if not path.name.startswith(db_schema.BASELINE):
            path.unlink()
    return str(folder)


@pytest.fixture
def engine(tmp_path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'data.db'}")
    yield engine
    engine.dispose()


@pytest.fixture
def run(engine, migrations, tmp_path):
    """upgrade() on this test's database; run.said holds what it printed."""
    def upgrade(**options):
        upgrade.said = []
        return db_schema.upgrade(engine, directory=migrations, backup_dir=str(tmp_path / 'backups'),
                                 say=upgrade.said.append, **options)
    upgrade.backups = lambda: sorted(p.name for p in (tmp_path / 'backups').glob('*'))
    upgrade.backup_dir = tmp_path / 'backups'
    return upgrade


def sql(engine, *statements):
    with engine.begin() as connection:
        for statement in statements:
            result = connection.execute(sa.text(statement))
        return result.fetchall() if result.returns_rows else None


def columns(engine, table):
    return {column['name'] for column in sa.inspect(engine).get_columns(table)}


def old_database(engine, migrations):
    """What a server from before versions were recorded holds: the first tables, some data, no version."""
    db_schema._migrate(engine, db_schema.BASELINE, migrations)
    sql(engine, 'DROP TABLE alembic_version',
        "INSERT INTO sections (_name, _abbreviation) VALUES ('Keep me', 'KEEP')")


def add_migration(migrations, body):
    """A made-up next version whose upgrade() is `body`."""
    head = db_schema.head(migrations)
    number = f'{int(head) + 1:04d}'
    lines = '\n'.join('    ' + line for line in body.splitlines())
    with open(os.path.join(migrations, 'versions', f'{number}_test.py'), 'w') as file:
        file.write(f"from alembic import op\nimport sqlalchemy as sa\nrevision = '{number}'\n"
                   f"down_revision = '{head}'\ndef upgrade():\n{lines}\n")
    return number


ADD_NICKNAME = ("with op.batch_alter_table('sections') as table:\n"
                "    table.add_column(sa.Column('nickname', sa.String(20), nullable=True))")


def kept(engine):
    return sql(engine, "SELECT _name FROM sections WHERE _abbreviation = 'KEEP'") == [('Keep me',)]


# --- the migrations themselves -------------------------------------------------------------------------------------

def test_the_migrations_build_exactly_what_the_models_describe(app, engine):
    """A model changed without a migration fails here: python scripts/db_upgrade.py new "what changed"."""
    from __init__ import db
    db_schema._migrate(engine, 'head', db_schema.MIGRATIONS)
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection, opts={'compare_type': True}), db.metadata)
    assert differences == []


def test_the_history_is_one_line():
    script = ScriptDirectory.from_config(db_schema.config())
    assert len(script.get_heads()) == 1, 'two migrations follow the same one; make one follow the other'


# --- what upgrade() finds ------------------------------------------------------------------------------------------

def test_an_empty_database_is_left_for_db_init(engine, run):
    assert run() == db_schema.EMPTY
    assert sa.inspect(engine).get_table_names() == []


def test_only_the_tables_the_app_makes_on_import_still_count_as_empty(engine, run):
    sql(engine, 'CREATE TABLE kit_setting (id INTEGER PRIMARY KEY)')
    assert run() == db_schema.EMPTY


def test_an_old_database_is_recorded_with_its_data_untouched(engine, migrations, run):
    old_database(engine, migrations)
    assert run() == db_schema.UNVERSIONED
    assert db_schema.recorded(engine) == db_schema.BASELINE and kept(engine)
    assert db_schema.state(engine, migrations) == db_schema.CURRENT
    assert run.backups() == []                      # nothing was pending


def test_tables_an_old_database_lacks_are_created(engine, migrations, run):
    old_database(engine, migrations)
    sql(engine, 'DROP TABLE role_setting', 'DROP TABLE leaderboard')
    run()
    assert {'role_setting', 'leaderboard'} <= set(sa.inspect(engine).get_table_names()) and kept(engine)
    assert [index['name'] for index in sa.inspect(engine).get_indexes('leaderboard')] == ['ix_leaderboard__timestamp']


def test_a_leftover_column_is_kept_and_mentioned(engine, migrations, run):
    old_database(engine, migrations)
    sql(engine, 'ALTER TABLE users ADD COLUMN kasm_server_needed BOOLEAN')
    run()
    assert 'kasm_server_needed' in columns(engine, 'users')
    assert any('users.kasm_server_needed' in line for line in run.said)


@pytest.mark.parametrize('change, named', [
    ('ALTER TABLE users DROP COLUMN token_version', 'users.token_version is missing'),
    ("ALTER TABLE sections ADD COLUMN campus VARCHAR(9) NOT NULL DEFAULT 'x'", None),
])
def test_a_database_that_does_not_match_is_refused_and_left_alone(engine, migrations, run, change, named):
    old_database(engine, migrations)
    sql(engine, change)
    if named is None:                               # an extra column with a default blocks nothing
        run()
        assert db_schema.recorded(engine) == db_schema.BASELINE
        return
    with pytest.raises(db_schema.Refused, match=named):
        run()
    assert db_schema.recorded(engine) is None and kept(engine)


def test_an_extra_column_that_requires_a_value_is_refused(engine, migrations, run):
    old_database(engine, migrations)
    sql(engine, 'DROP TABLE cors_audit', 'DROP TABLE sections',
        'CREATE TABLE sections (id INTEGER PRIMARY KEY, _name VARCHAR(255), _abbreviation VARCHAR(255), '
        'campus VARCHAR(9) NOT NULL)')
    with pytest.raises(db_schema.Refused, match='sections.campus .*requires a value'):
        run()
    assert 'cors_audit' not in sa.inspect(engine).get_table_names()    # refused before creating anything


def test_pending_migrations_are_backed_up_then_applied(engine, migrations, run):
    old_database(engine, migrations)
    number = add_migration(migrations, ADD_NICKNAME)
    run()
    assert db_schema.recorded(engine) == number and 'nickname' in columns(engine, 'sections') and kept(engine)
    [name] = run.backups()
    copy = sa.create_engine(f'sqlite:///{run.backup_dir / name}')
    assert 'nickname' not in columns(copy, 'sections') and kept(copy)    # the database as it was
    run()
    assert run.backups() == [name] and any('up to date' in line for line in run.said)


def test_a_failed_migration_keeps_the_backup_and_blocks_further_tries(engine, migrations, run):
    old_database(engine, migrations)
    run()                                           # at the first version
    good = add_migration(migrations, ADD_NICKNAME)
    add_migration(migrations, "raise RuntimeError('disk on fire')")
    with pytest.raises(db_schema.Refused, match='disk on fire') as refusal:
        run()
    [backup, marker] = sorted(run.backups(), key=lambda name: name == db_schema.FAILED_MARKER)
    assert marker == db_schema.FAILED_MARKER and backup in str(refusal.value)
    assert db_schema.recorded(engine) == good and kept(engine)    # the migration that finished stays recorded
    with pytest.raises(db_schema.Refused, match='earlier upgrade failed'):
        run()                                       # what a restarting container does
    assert sorted(run.backups()) == sorted([backup, marker])


def test_without_a_backup_nothing_is_applied_unless_allowed(engine, migrations, run, monkeypatch):
    old_database(engine, migrations)
    number = add_migration(migrations, ADD_NICKNAME)
    monkeypatch.setattr(db_schema, 'backup', lambda *args: None)
    with pytest.raises(db_schema.Refused, match='ALLOW_NO_BACKUP'):
        run()
    assert 'nickname' not in columns(engine, 'sections')
    run(allow_no_backup=True)
    assert db_schema.recorded(engine) == number


def test_a_database_from_a_newer_release_is_refused(engine, migrations, run):
    old_database(engine, migrations)
    run()
    sql(engine, "UPDATE alembic_version SET version_num = '9999'")
    assert db_schema.state(engine, migrations) == db_schema.NEWER
    with pytest.raises(db_schema.Refused, match='newer release'):
        run()
    assert 'newer release' in db_schema.warning(engine, migrations)


def test_the_start_warning_names_the_command(engine, migrations, run):
    assert db_schema.warning(engine, migrations) is None            # empty
    old_database(engine, migrations)
    assert 'scripts/db_upgrade.py' in db_schema.warning(engine, migrations)
    run()
    assert db_schema.warning(engine, migrations) is None


def test_a_rebuild_replaces_a_stale_version_and_clears_a_failure(engine, migrations, run):
    old_database(engine, migrations)
    run()
    sql(engine, "UPDATE alembic_version SET version_num = '9999'")
    run.backup_dir.mkdir(exist_ok=True)
    (run.backup_dir / db_schema.FAILED_MARKER).write_text('failed\n')
    db_schema.stamp(engine, migrations, str(run.backup_dir))
    assert db_schema.recorded(engine) == db_schema.head(migrations)
    assert run.backups() == []


def test_a_new_migration_holds_the_difference_from_the_models(app, tmp_path):
    """Against a copy of every real migration, so it is numbered after the newest one and holds only the change."""
    from __init__ import db
    folder = str(tmp_path / 'all-migrations')
    shutil.copytree(db_schema.MIGRATIONS, folder, ignore=shutil.ignore_patterns('__pycache__'))
    following = f'{int(db_schema.head(folder)) + 1:04d}_'
    metadata = sa.MetaData()
    for table in db.metadata.tables.values():
        table.to_metadata(metadata)
    metadata.tables['sections'].append_column(sa.Column('nickname', sa.String(20)))
    path = db_schema.new_migration('add a section nickname', metadata, folder)
    with open(path) as file:
        text = file.read()
    assert os.path.basename(path).startswith(following) and "'nickname'" in text and 'create_table' not in text


def test_a_database_from_the_last_release_gains_the_frontend_tables_and_keeps_its_data(engine, run, tmp_path):
    """A database as v0.3.0 left it (version 0001) is brought up to the newest version, with a backup first."""
    db_schema._migrate(engine, '0001', db_schema.MIGRATIONS)
    sql(engine, "INSERT INTO sections (_name, _abbreviation) VALUES ('Keep me', 'KEEP')")
    db_schema.upgrade(engine, backup_dir=str(tmp_path / 'backups'), say=lambda line: None)
    assert db_schema.recorded(engine) == db_schema.head() and kept(engine)
    assert 'kit' in columns(engine, 'users')
    assert {'frontend_setting', 'frontend_origin', 'kit_rule', 'frontend_audit'} <= set(sa.inspect(engine).get_table_names())
    assert [p.name.startswith('pre-upgrade-') for p in (tmp_path / 'backups').iterdir()] == [True]


# --- the commands and where they run -------------------------------------------------------------------------------

def _scripts(tmp_path):
    """Run a script on a new database named by URI, which db_init has no way to back up."""
    env = dict(os.environ, SQLALCHEMY_DATABASE_URI=f"sqlite:///{tmp_path / 'new.db'}", FORCE_YES='true')
    env.pop('ALLOW_NO_BACKUP', None)
    def script(*arguments, expect=0):
        done = subprocess.run([sys.executable, *arguments], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        assert done.returncode == expect, done.stdout + done.stderr
        return done.stdout + done.stderr
    return script


def test_db_init_needs_a_backup_only_when_there_is_data_to_lose(tmp_path):
    script = _scripts(tmp_path)
    script('scripts/db_init.py')                    # empty: nothing to back up
    refused = script('scripts/db_init.py', expect=1)
    assert 'Refusing to drop the database without a rollback point' in refused


def test_db_init_records_the_version_and_the_command_reports_it(tmp_path):
    script = _scripts(tmp_path)
    script('scripts/db_init.py')
    version = db_schema.head()
    assert f'current (version {version})' in script('scripts/db_upgrade.py', 'status')
    again = script('scripts/db_upgrade.py')
    assert 'up to date' in again and 'database is behind' not in again


def test_a_database_that_cannot_be_reached_is_reported_in_words(tmp_path):
    env = dict(os.environ, SQLALCHEMY_DATABASE_URI=f"sqlite:///{tmp_path / 'no-such-folder' / 'x.db'}")
    done = subprocess.run([sys.executable, 'scripts/db_upgrade.py'], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 1
    assert 'UPGRADE REFUSED: the database could not be used: unable to open database file' in done.stderr
    assert 'Traceback' not in done.stderr


def test_docker_upgrades_after_first_setup_and_before_the_server():
    with open(os.path.join(ROOT, 'entrypoint.sh')) as file:
        lines = [line.strip() for line in file if line.strip() and not line.strip().startswith('#')]
    upgrade = lines.index('python scripts/db_upgrade.py')
    assert lines.index('FORCE_YES=true python scripts/db_init.py') < upgrade < lines.index('exec gunicorn main:app "$@"')
    assert 'set -e' in lines                        # a refused upgrade stops the container
