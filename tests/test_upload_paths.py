"""Usernames and picture filenames are used to build file paths, so neither may lead out of the uploads folder.

Every test works inside a temporary folder: tmp/app/uploads is the uploads folder, and tmp/app/secrets and
tmp/outside stand for the things next to it (the database, the settings) that must never be read, written, moved or
removed through an account."""
import base64
import itertools

import pytest
from werkzeug.exceptions import BadRequest

from __init__ import db
from conftest import ADMIN, login
from model.user import User

PASSWORD = '123Qwerty!x'
_numbers = itertools.count()


@pytest.fixture
def folders(app, tmp_path, monkeypatch):
    """The uploads folder moved into tmp_path, with a marker file beside it and one above it."""
    uploads = tmp_path / 'app' / 'uploads'
    (uploads / 'default').mkdir(parents=True)
    (uploads / 'default' / 'default.png').write_bytes(b'default picture')
    (tmp_path / 'app' / 'secrets').mkdir()
    (tmp_path / 'app' / 'secrets' / 'key.txt').write_bytes(b'TOP-SECRET')
    monkeypatch.setitem(app.config, 'UPLOAD_FOLDER', str(uploads))
    return tmp_path


def everything(folder):
    return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob('*') if path.is_file()}


@pytest.fixture
def account(app):
    """make(uid) creates an account the way an older release would have: whatever the username is."""
    made = []

    def make(uid=None, **columns):
        with app.app_context():
            user = User(name='Probe', uid=f'probe-{next(_numbers)}', password=PASSWORD)
            if uid is not None:
                user._uid = uid
            for column, value in columns.items():
                setattr(user, column, value)
            db.session.add(user)
            db.session.commit()
            made.append(user.id)
            return user.uid

    yield make
    with app.app_context():
        for user_id in made:
            user = db.session.get(User, user_id)
            if user:
                db.session.delete(user)
        db.session.commit()


def signed_in(app, uid):
    client = app.test_client()
    assert client.post('/api/authenticate', json={'uid': uid, 'password': PASSWORD}).status_code == 200
    return client


PICTURE = {'pfp': base64.b64encode(b'attacker bytes').decode()}
BAD_NAMES = ['../secrets', '../../outside', '/etc', 'a/b', 'a\\b', '.', '..', 'x\x00y', 'line\nbreak', 'default', 'DEFAULT']


# --- new values are refused ----------------------------------------------------------------------------------------

@pytest.mark.parametrize('uid', BAD_NAMES)
def test_sign_up_refuses_a_username_that_is_not_a_plain_name(app, folders, uid):
    for url in ('/api/user', '/api/user/guest'):
        response = app.test_client().post(url, json={'name': 'Probe', 'uid': uid, 'password': PASSWORD})
        assert response.status_code == 400, f'{url} accepted {uid!r}'
    with app.app_context():
        assert User.query.filter_by(_uid=uid).first() is None


@pytest.mark.parametrize('uid', ['ada', 'ada.lovelace@example.org', 'Ada Lovelace', 'a-b_c.d', 'jürgen', '...x'])
def test_ordinary_usernames_still_work(app, uid):
    with app.app_context():
        assert User(name='Probe', uid=uid, password=PASSWORD).uid == uid


@pytest.mark.parametrize('uid', BAD_NAMES)
def test_a_username_cannot_be_changed_to_one(app, folders, account, uid):
    own = account()
    before = everything(folders)
    assert signed_in(app, own).put('/api/user', json={'uid': uid}).status_code == 400
    with app.app_context():
        assert User.query.filter_by(_uid=own).first() is not None
    assert everything(folders) == before


@pytest.mark.parametrize('pfp', ['../../secrets/key.txt', '/etc/passwd', 'a/b.png', '..', 'a\\b.png'])
def test_the_picture_filename_cannot_be_set_to_a_path(app, folders, account, pfp):
    own = account()
    assert signed_in(app, own).put('/api/user', json={'pfp': pfp}).status_code == 400
    with app.app_context():
        assert User.query.filter_by(_uid=own).first().pfp != pfp
    with app.app_context(), pytest.raises(BadRequest):
        User(name='Probe', uid='someone-new', password=PASSWORD, pfp=pfp)


# --- values already stored by an older release are harmless ----------------------------------------------------------

def test_a_stored_picture_path_reads_nothing(app, folders, account):
    for path in ('../../secrets/key.txt', str(folders / 'app' / 'secrets' / 'key.txt')):
        uid = account(_pfp=path)
        (folders / 'app' / 'uploads' / uid).mkdir()        # as after any real upload, so '..' resolves
        response = signed_in(app, uid).get('/api/id/pfp')
        assert response.status_code != 200, f'read {path}'
        assert base64.b64encode(b'TOP-SECRET') not in response.data


def test_a_stored_username_path_writes_nothing(app, folders, account):
    uid = account('../../outside')
    before = everything(folders)
    assert signed_in(app, uid).put('/api/id/pfp', json=PICTURE).status_code != 200
    assert everything(folders) == before and not (folders / 'outside').exists()


def test_a_stored_username_path_moves_nothing_when_renamed(app, folders, account):
    uid = account('../secrets')
    before = everything(folders)
    assert signed_in(app, uid).put('/api/user', json={'uid': 'renamed-away'}).status_code == 200
    assert everything(folders) == before


def test_removing_a_picture_cannot_delete_another_file(app, folders, account):
    uid = account(_pfp='../../secrets/key.txt')
    (folders / 'app' / 'uploads' / uid).mkdir()
    before = everything(folders)
    login(app, ADMIN).delete(f'/api/id/pfp?uid={uid}')
    assert everything(folders) == before


def test_a_link_inside_the_uploads_folder_is_not_followed_out_of_it(app, folders, account):
    uid = account(_pfp='key.txt')
    (folders / 'app' / 'uploads' / uid).symlink_to(folders / 'app' / 'secrets', target_is_directory=True)
    before = everything(folders / 'app' / 'secrets')
    client = signed_in(app, uid)
    assert client.get('/api/id/pfp').status_code != 200
    assert client.put('/api/id/pfp', json=PICTURE).status_code != 200
    assert everything(folders / 'app' / 'secrets') == before


# --- pictures still work -----------------------------------------------------------------------------------------

def test_a_picture_can_still_be_uploaded_read_renamed_and_removed(app, folders, account):
    uid = account()
    client = signed_in(app, uid)
    assert client.put('/api/id/pfp', json=PICTURE).status_code == 200
    assert client.get('/api/id/pfp').get_json()['pfp'] == PICTURE['pfp']
    uploads = folders / 'app' / 'uploads'
    assert (uploads / uid / f'{uid}.png').read_bytes() == b'attacker bytes'
    assert client.put('/api/user', json={'uid': f'{uid}-new'}).status_code == 200
    assert (uploads / f'{uid}-new' / f'{uid}.png').exists() and not (uploads / uid).exists()
    assert login(app, ADMIN).delete(f'/api/id/pfp?uid={uid}-new').status_code == 200
    assert not (uploads / f'{uid}-new' / f'{uid}.png').exists()
