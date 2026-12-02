"""Resume API: one resume per person, readable by everyone signed in, changed only by its owner; every field is checked."""
import pytest

from conftest import ADMIN, MEMBER, STAFF, login

URL = '/api/resume'
FULL = {
    'headline': 'Operations lead', 'summary': 'Keeps the team moving.', 'location': 'Remote',
    'skills': ['Planning', 'Budgets', 'planning', '  '],
    'experience': [{'role': 'Manager', 'company': 'Acme', 'start': '2022', 'end': '2025', 'details': 'Ran the team.'}, {}],
    'education': [{'school': 'State University', 'degree': 'BA', 'start': '2016', 'end': '2020'}],
    'links': [{'label': 'Site', 'url': 'https://example.com'}],
}


@pytest.fixture(autouse=True)
def clean(app):
    from __init__ import db
    from model.resume import Resume
    with app.app_context():
        Resume.query.delete()
        db.session.commit()


def test_anonymous_cannot_touch_resumes(app):
    anonymous = login(app, None)
    for call in (anonymous.get(URL), anonymous.put(URL, json=FULL), anonymous.delete(URL), anonymous.get(URL + '/people'), anonymous.get(f'{URL}/{MEMBER}')):
        assert call.status_code == 401


def test_a_new_person_gets_an_empty_resume(app):
    body = login(app, MEMBER).get(URL).get_json()
    assert body['uid'] == MEMBER and body['headline'] == '' and body['skills'] == [] and body['updated_at'] is None


def test_save_and_read_back_cleaned(app):
    member = login(app, MEMBER)
    saved = member.put(URL, json=FULL)
    assert saved.status_code == 200
    body = saved.get_json()
    assert body['skills'] == ['Planning', 'Budgets']                 # blanks and repeats are dropped
    assert len(body['experience']) == 1 and body['experience'][0]['company'] == 'Acme'   # the empty row is dropped
    assert member.get(URL).get_json()['headline'] == 'Operations lead'
    assert member.put(URL, json={'headline': 'Changed'}).get_json()['skills'] == []      # a save replaces the whole document


def test_everyone_signed_in_can_read_but_not_change_someone_elses(app):
    login(app, MEMBER).put(URL, json=FULL)
    for who in (STAFF, ADMIN):
        assert login(app, who).get(f'{URL}/{MEMBER}').get_json()['headline'] == 'Operations lead'
    assert login(app, STAFF).get(f'{URL}/nobody-here').status_code == 404
    assert login(app, STAFF).get(f'{URL}/{ADMIN}').status_code == 404       # no resume written yet
    assert login(app, STAFF).get(URL).get_json()['uid'] == STAFF            # /api/resume is always my own


def test_directory_lists_people_with_something_written(app):
    login(app, MEMBER).put(URL, json=FULL)
    login(app, STAFF).put(URL, json={'location': 'Only a place'})            # no headline or summary: not listed
    people = login(app, ADMIN).get(URL + '/people').get_json()['people']
    assert [p['uid'] for p in people] == [MEMBER]
    assert people[0]['headline'] == 'Operations lead'


def test_delete(app):
    member = login(app, MEMBER)
    assert member.delete(URL).status_code == 404
    member.put(URL, json=FULL)
    assert member.delete(URL).status_code == 200
    assert member.get(f'{URL}/{MEMBER}').status_code == 404


@pytest.mark.parametrize('body,fragment', [
    (['x'], 'object'),
    ({'headline': 'x' * 121}, 'headline'),
    ({'summary': 'x' * 1501}, 'summary'),
    ({'headline': 5}, 'headline'),
    ({'skills': 'Planning'}, 'skills'),
    ({'skills': ['x'] * 31}, 'skills'),
    ({'skills': ['x' * 41]}, 'skill'),
    ({'experience': [{'company': 'Acme'}]}, 'role'),
    ({'experience': ['Manager']}, 'object'),
    ({'experience': [{'role': 'x'}] * 21}, 'experience'),
    ({'education': [{'degree': 'BA'}]}, 'school'),
    ({'links': [{'label': 'Site', 'url': 'javascript:alert(1)'}]}, 'https://'),
    ({'links': [{'label': 'Site', 'url': 'https://a b'}]}, 'https://'),
    ({'links': [{'label': 'Site'}]}, 'label, url'),
])
def test_bad_resumes_are_refused(app, body, fragment):
    r = login(app, MEMBER).put(URL, json=body)
    assert r.status_code == 400 and fragment in r.get_json()['message']
