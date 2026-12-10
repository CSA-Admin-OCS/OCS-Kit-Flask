"""The kit called vanilla is now called website (it is core only: a static Website site needs no backend). The old
name keeps working wherever a kit is named, and a database upgrade renames it wherever it is stored."""
import json
import os

import pytest
import sqlalchemy as sa

import db_schema
import features
import roles
from conftest import ADMIN, MEMBER, ROOT, login


def test_the_kits_are_website_education_and_business():
    with open(os.path.join(ROOT, 'kits', 'catalog.json'), encoding='utf-8') as fh:
        kits = json.load(fh)['kits']
    assert list(kits) == ['website', 'education', 'business']
    assert kits['website']['features'] == ['core'] and kits['website']['name'] == 'OCS Website'


@pytest.mark.parametrize('written', ['vanilla', ' Vanilla ', 'VANILLA', 'website'])
def test_kit_in_the_environment_may_still_say_vanilla(written, monkeypatch):
    assert features.resolve(written, '') == ('website', False, ['core'])
    monkeypatch.setenv('KIT', written)
    monkeypatch.setattr(features, 'stored_kit', lambda: None)
    assert roles.kit_config()['name'] == 'OCS Website'


def test_only_the_old_name_is_translated_and_the_apis_stay_exact():
    assert features.kit_id('vanilla') == 'website' and features.kit_id('Vanilla') == 'Vanilla'


def test_an_unknown_kit_is_still_refused():
    with pytest.raises(features.FeatureConfigError, match="Unknown KIT 'chocolate'"):
        features.resolve('chocolate', '')


def test_the_apis_take_the_old_name_and_answer_with_the_new_one(app):
    admin = login(app, ADMIN)
    assert admin.put('/api/kit/admin/kit', json={'kit': 'vanilla'}).status_code == 200
    assert app.test_client().get('/api/kit').get_json()['kit'] == 'website'
    assert admin.put('/api/frontends/origin', json={'origin': 'https://old.example.org', 'kit': 'vanilla'}).status_code == 200
    assert admin.put('/api/frontends/account', json={'uid': MEMBER, 'kit': 'vanilla'}).status_code == 200
    assert admin.put('/api/frontends/rule', json={'kit': 'vanilla', 'request': 'GET /api/user', 'level': 'staff'}).status_code == 200
    saved = admin.get('/api/frontends').get_json()
    assert saved['frontends'][0]['kit'] == 'website' and saved['rules'][0]['kit'] == 'website'
    assert saved['accounts']['assigned']['website'] >= 1 and 'vanilla' not in saved['kits']


def test_an_old_backup_with_vanilla_accounts_imports_as_website(app):
    from __init__ import db
    from model.user import User
    admin = login(app, ADMIN)
    users = [{'name': 'Old', 'uid': 'kit-was-vanilla', 'password': '123Qwerty!x', 'kit': 'vanilla'}]
    assert admin.post('/api/export/import/users', json={'users': users}).status_code == 200
    with app.app_context():
        user = User.query.filter_by(_uid='kit-was-vanilla').first()
        kit = user.kit
        db.session.delete(user)
        db.session.commit()
    assert kit == 'website'


def test_the_upgrade_renames_every_stored_vanilla(tmp_path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'data.db'}")
    db_schema._migrate(engine, '0003', db_schema.MIGRATIONS)
    with engine.begin() as connection:
        run = lambda statement: connection.execute(sa.text(statement))
        run("INSERT INTO kit_setting (id, kit, updated_at) VALUES (1, 'vanilla', '2026-12-01')")
        run("INSERT INTO frontend_origin (origin, kit) VALUES ('https://a.example.org', 'vanilla'), ('https://b.example.org', 'business')")
        run("INSERT INTO kit_rule (kit, request, level) VALUES ('vanilla', 'GET /api/user', 'staff')")
        run("INSERT INTO users (_name, _uid, _email, _password, _role, token_version, kit) VALUES "
            "('A', 'a', '?', 'x', 'User', 0, 'vanilla'), ('B', 'b', '?', 'x', 'User', 0, NULL)")
    db_schema.upgrade(engine, backup_dir=str(tmp_path / 'backups'), say=lambda line: None)
    with engine.connect() as connection:
        read = lambda statement: [tuple(row) for row in connection.execute(sa.text(statement))]
        assert read('SELECT kit FROM kit_setting') == [('website',)]
        assert sorted(read('SELECT origin, kit FROM frontend_origin')) == [('https://a.example.org', 'website'), ('https://b.example.org', 'business')]
        assert read('SELECT kit FROM kit_rule') == [('website',)]
        assert sorted(read('SELECT _uid, kit FROM users')) == [('a', 'website'), ('b', None)]
    assert db_schema.recorded(engine) == db_schema.head()
    engine.dispose()
