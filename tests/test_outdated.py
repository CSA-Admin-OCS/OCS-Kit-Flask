"""597 Outdated Database (outdated_database.py): the answer while the database is older than the code."""
import os
import subprocess
import sys
import textwrap

import pytest
import sqlalchemy as sa

import db_schema
import outdated_database
from conftest import ADMIN, login

ROOT = db_schema.ROOT


@pytest.fixture
def watch(app, monkeypatch):
    """The app's watch, with the answer to "is it outdated?" under the test's control. It is reset afterwards."""
    watch = app.extensions['outdated_database']
    state = {'outdated': True, 'now': 0.0, 'asked': 0}

    def check():
        state['asked'] += 1
        if state['outdated'] == 'unreachable':
            raise RuntimeError('database down')
        return state['outdated']
    monkeypatch.setattr(watch, 'check', check)
    monkeypatch.setattr(watch, 'clock', lambda: state['now'])
    watch.reset()
    yield state
    watch.reset()


# --- what is answered ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize('url', ['/', '/help/', '/login', '/jumpstart/', '/users/table2', '/no-such-page'])
def test_pages_say_what_to_run_with_the_status_597(app, watch, url):
    response = app.test_client().get(url)
    assert response.status == '597 Outdated Database' and response.status_code == 597
    page = response.get_data(as_text=True)
    assert 'Outdated Database' in page and 'python scripts/db_upgrade.py' in page
    assert 'console.error("597 Outdated Database: ' in page          # seen in the console even if opened later
    assert response.mimetype == 'text/html' and response.headers['Cache-Control'] == 'no-store'


@pytest.mark.parametrize('method, url', [('GET', '/api/kit'), ('GET', '/api/user'), ('POST', '/api/authenticate'),
                                         ('POST', '/run/python')])
def test_the_api_answers_in_json_with_the_status_597(app, watch, method, url):
    response = app.test_client().open(url, method=method, json={})
    assert response.status == '597 Outdated Database'
    body = response.get_json()
    assert body['error'] == 'Outdated Database' and 'scripts/db_upgrade.py' in body['message']


def test_a_website_can_read_the_answer(app, watch):
    client, site = app.test_client(), 'http://localhost:4500'
    preflight = client.options('/api/user', headers={'Origin': site, 'Access-Control-Request-Method': 'GET'})
    assert preflight.status_code == 200
    response = client.get('/api/user', headers={'Origin': site})
    assert response.status_code == 597 and response.headers['Access-Control-Allow-Origin'] == site


def test_static_files_are_still_served(app, watch):
    assert app.test_client().get('/static/css/theme.css').status_code == 200


def test_neither_answer_reads_the_database(app, watch):
    """Whoever is signed in, and the pages' layout, would read the very tables that are out of date."""
    watch['outdated'] = False
    client = login(app, ADMIN)
    app.extensions['outdated_database'].reset()
    watch['outdated'] = True
    queries = []
    from __init__ import db
    with app.app_context():
        engine = db.engine
    listener = lambda *args: queries.append(args[2])
    sa.event.listen(engine, 'before_cursor_execute', listener)
    try:
        assert client.get('/help/').status_code == 597
    finally:
        sa.event.remove(engine, 'before_cursor_execute', listener)
    assert not any('users' in query for query in queries), queries


# --- when it is asked -------------------------------------------------------------------------------------------------

def test_an_upgrade_is_noticed_within_seconds_and_then_never_asked_again(app, watch):
    client = app.test_client()
    assert client.get('/help/').status_code == 597 and watch['asked'] == 1
    assert client.get('/help/').status_code == 597 and watch['asked'] == 1          # not on every request
    watch['outdated'] = False                                                       # the upgrade ran
    watch['now'] += outdated_database.RECHECK_SECONDS
    assert client.get('/help/').status_code == 200 and watch['asked'] == 2
    watch['now'] += 1000
    assert client.get('/help/').status_code == 200 and watch['asked'] == 2


def test_when_it_cannot_tell_requests_go_on_and_it_asks_again(app, watch):
    watch['outdated'] = 'unreachable'
    client = app.test_client()
    assert client.get('/help/').status_code != 597
    watch['outdated'] = True
    watch['now'] += outdated_database.RECHECK_SECONDS
    assert client.get('/help/').status_code == 597


# --- what counts as outdated ------------------------------------------------------------------------------------------

@pytest.fixture
def engine(tmp_path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'data.db'}")
    yield engine
    engine.dispose()


def run(engine, statement):
    with engine.begin() as connection:
        connection.execute(sa.text(statement))


def test_what_counts_as_outdated(app, engine):
    from __init__ import db
    outdated = lambda: db_schema.outdated(engine, db.metadata)
    assert outdated() is False                                          # empty: db_init has yet to set it up
    db.metadata.create_all(engine)
    assert outdated() is False                                          # complete, even with no version recorded
    run(engine, 'ALTER TABLE users DROP COLUMN kit')
    assert db_schema.missing(engine, db.metadata) == ['users.kit'] and outdated() is True
    db_schema.stamp(engine)
    run(engine, 'ALTER TABLE users ADD COLUMN kit VARCHAR(32)')
    assert outdated() is False                                          # at the newest version
    run(engine, "UPDATE alembic_version SET version_num = '0001'")
    assert outdated() is True                                           # migrations pending
    run(engine, "UPDATE alembic_version SET version_num = '9999'")
    assert outdated() is False                                          # newer than the code is a different problem


def test_an_old_database_gets_597_until_it_is_upgraded_without_a_restart(tmp_path):
    """The real thing, in its own process: a database from before the kit column, signed in as someone."""
    database = tmp_path / 'old.db'
    script = textwrap.dedent('''
        import time
        import sqlalchemy as sa
        import db_schema
        old = sa.create_engine('sqlite:///' + DATABASE)
        db_schema._migrate(old, '0001', db_schema.MIGRATIONS)
        with old.begin() as connection:
            connection.execute(sa.text('DROP TABLE alembic_version'))

        from __init__ import app, db
        app.config['SKIP_DATABASE_VERSION_CHECK'] = True
        import outdated_database
        import main
        outdated_database.RECHECK_SECONDS = 0
        client = app.test_client()
        with client.session_transaction() as session:
            session['_user_id'] = '1:0'
        print('before:', client.get('/help/').status, '|', client.get('/api/kit').status)
        with app.app_context():
            db_schema.upgrade(db.engine, backup_dir=BACKUPS, say=lambda line: None)
        print('after:', client.get('/help/').status, '|', client.get('/api/kit').status)
    ''')
    script = f'DATABASE = {str(database)!r}\nBACKUPS = {str(tmp_path / "backups")!r}\n' + script
    env = dict(os.environ, SQLALCHEMY_DATABASE_URI=f'sqlite:///{database}')
    done = subprocess.run([sys.executable, '-c', script], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    assert 'before: 597 Outdated Database | 597 Outdated Database' in done.stdout, done.stdout
    assert 'after: 200 OK | 200 OK' in done.stdout, done.stdout
