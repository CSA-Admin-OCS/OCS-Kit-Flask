"""The site's brand (GET /api/kit/brand, PUT/DELETE /api/kit/admin/brand): anyone reads it, only admins change it, a
change touches only the fields sent, and addresses must be web links or site paths."""
import pytest

from conftest import ADMIN, MEMBER, STAFF, login

PUBLIC = '/api/kit/brand'
ADMIN_URL = '/api/kit/admin/brand'
EMPTY = {'name': '', 'tagline': '', 'hero_text': '', 'logo_url': '', 'hero_image_url': ''}


def test_unbranded_site_answers_every_field_empty_to_anyone(app):
    r = login(app, None).get(PUBLIC)
    assert r.status_code == 200 and r.get_json() == EMPTY


def test_admin_sets_fields_and_everyone_sees_them(app):
    r = login(app, ADMIN).put(ADMIN_URL, json={'name': 'Acme Co', 'logo_url': 'https://acme.example/logo.png'})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert r.get_json() == {**EMPTY, 'name': 'Acme Co', 'logo_url': 'https://acme.example/logo.png'}
    assert login(app, None).get(PUBLIC).get_json()['name'] == 'Acme Co'


def test_a_change_touches_only_the_fields_sent_and_empty_clears_one(app):
    admin = login(app, ADMIN)
    admin.put(ADMIN_URL, json={'name': 'Acme Co', 'tagline': 'We make things'})
    assert admin.put(ADMIN_URL, json={'hero_text': 'Welcome'}).get_json() == {**EMPTY, 'name': 'Acme Co', 'tagline': 'We make things', 'hero_text': 'Welcome'}
    assert admin.put(ADMIN_URL, json={'tagline': ''}).get_json()['tagline'] == ''


def test_delete_goes_back_to_unbranded(app):
    admin = login(app, ADMIN)
    admin.put(ADMIN_URL, json={'name': 'Acme Co'})
    r = admin.delete(ADMIN_URL)
    assert r.status_code == 200 and r.get_json() == EMPTY
    assert login(app, None).get(PUBLIC).get_json() == EMPTY


@pytest.mark.parametrize('who,status', [(None, 401), (MEMBER, 403), (STAFF, 403)])
def test_only_admins_change_it(app, who, status):
    client = login(app, who)
    assert client.put(ADMIN_URL, json={'name': 'Nope'}).status_code == status
    assert client.delete(ADMIN_URL).status_code == status
    assert login(app, None).get(PUBLIC).get_json()['name'] == ''


@pytest.mark.parametrize('body', [
    None, [], {}, {'colour': 'red'}, {'name': 5}, {'name': 'x' * 81},
    {'logo_url': 'javascript:alert(1)'}, {'logo_url': '//evil.example/x.png'}, {'logo_url': 'data:image/png;base64,AA'},
    {'hero_image_url': 'https://ok.example/a b.png'}, {'logo_url': 'https://ok.example/"onerror="x'},
])
def test_bad_bodies_are_refused(app, body):
    r = login(app, ADMIN).put(ADMIN_URL, json=body)
    assert r.status_code == 400, r.get_data(as_text=True)
    assert login(app, None).get(PUBLIC).get_json() == EMPTY


def test_site_paths_and_http_links_are_accepted(app):
    r = login(app, ADMIN).put(ADMIN_URL, json={'logo_url': '/images/logo.png', 'hero_image_url': 'http://cdn.example/hero.jpg'})
    assert r.status_code == 200
    assert r.get_json()['logo_url'] == '/images/logo.png'
