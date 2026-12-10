"""Signing up on each kit: a Business member signs up with any plain user ID and can then sign in and use the site;
every other kit still asks GitHub whether the user ID is an account (SIGNUP_GITHUB_CHECK=auto). The setting can force
the check on or off for any kit."""
import pytest

from conftest import ADMIN, PASSWORD, login

KIT_URL = '/api/kit/admin/kit'


@pytest.fixture
def on_kit(app):
    """Switch the running kit (as an admin would from the dashboard); conftest forgets it after the test."""
    def switch(kit):
        r = login(app, ADMIN).put(KIT_URL, json={'kit': kit})
        assert r.status_code == 200, r.get_data(as_text=True)
    return switch


@pytest.fixture
def github(monkeypatch):
    """Stands in for GitHub: records every user ID it is asked about; `known` are the accounts that exist."""
    from model.github import GitHubUser
    asked = []
    known = set()

    def get(self, uid):
        asked.append(uid)
        return ({'login': uid}, 200) if uid in known else ({'message': 'Not Found'}, 404)
    monkeypatch.setattr(GitHubUser, 'get', get)
    return {'asked': asked, 'known': known}


@pytest.fixture
def check(app):
    """Set SIGNUP_GITHUB_CHECK for one test."""
    before = app.config.get('SIGNUP_GITHUB_CHECK')
    yield lambda value: app.config.__setitem__('SIGNUP_GITHUB_CHECK', value)
    app.config['SIGNUP_GITHUB_CHECK'] = before


def _signup(app, uid, **extra):
    body = {'name': 'Jordan Lee', 'uid': uid, 'email': f'{uid}@example.org', 'password': PASSWORD}
    body.update(extra)
    return login(app, None).post('/api/user', json=body)


def test_business_member_signs_up_with_any_user_id_then_signs_in_and_uses_the_site(app, on_kit, github, check):
    check('auto')
    on_kit('business')
    made = _signup(app, 'jordan.lee')
    assert made.status_code == 200, made.get_data(as_text=True)
    assert github['asked'] == []                                    # GitHub was never asked
    assert made.get_json()['role_label'] == 'Member'

    client = app.test_client()
    signed_in = client.post('/api/authenticate', json={'uid': 'jordan.lee', 'password': PASSWORD}, headers={'X-Origin': 'client'})
    assert signed_in.status_code == 200
    me = client.get('/api/id')
    assert me.status_code == 200 and me.get_json()['uid'] == 'jordan.lee'
    assert me.get_json()['is_admin'] is False and 'password' not in me.get_json()
    # the Business site's own features answer for the new member
    event = client.post('/api/calendar/events', json={'title': 'Kickoff', 'start': '2026-12-01T09:00', 'end': '2026-12-01T10:00'})
    assert event.status_code == 201, event.get_data(as_text=True)
    assert client.post('/api/usage/track', json={'path': '/business/calendar/'}).status_code in (200, 201, 204)


@pytest.mark.parametrize('uid', ['a', 'has space', 'semi;colon', '<script>', '-leading-dash', 'x' * 40])
def test_business_user_id_must_still_be_a_plain_handle(app, on_kit, github, check, uid):
    check('auto')
    on_kit('business')
    r = _signup(app, uid)
    assert r.status_code == 400, r.get_data(as_text=True)
    assert github['asked'] == []


def test_education_still_requires_a_github_account(app, on_kit, github, check):
    check('auto')
    on_kit('education')
    refused = _signup(app, 'not-on-github')
    assert refused.status_code == 404
    assert 'not a valid GitHub account' in refused.get_json()['message']
    github['known'].add('real-coder')
    assert _signup(app, 'real-coder').status_code == 200
    assert github['asked'] == ['not-on-github', 'real-coder']


@pytest.mark.parametrize('kit', ['website', 'education'])
def test_check_can_be_turned_off_for_any_kit(app, on_kit, github, check, kit):
    check('false')
    on_kit(kit)
    assert _signup(app, f'plain-{kit}').status_code == 200
    assert github['asked'] == []


def test_check_can_be_forced_on_for_business(app, on_kit, github, check):
    check('true')
    on_kit('business')
    assert _signup(app, 'forced-check').status_code == 404
    assert github['asked'] == ['forced-check']


def test_changing_a_user_id_is_checked_the_same_way(app, on_kit, github, check):
    check('auto')
    on_kit('business')
    assert _signup(app, 'renamer').status_code == 200
    client = app.test_client()
    client.post('/api/authenticate', json={'uid': 'renamer', 'password': PASSWORD}, headers={'X-Origin': 'client'})
    assert client.put('/api/user', json={'uid': 'bad name'}).status_code == 400
    assert github['asked'] == []
