"""Calendar API: everyone signed in sees every event and can add their own; only an event's author, staff and
admins change or delete it; dates and lengths are checked."""
import pytest

from conftest import ADMIN, MEMBER, PASSWORD, STAFF, login

URL = '/api/calendar/events'


def _event(**over):
    base = {'title': 'Planning', 'start': '2026-12-01T09:00', 'end': '2026-12-01T10:00'}
    base.update(over)
    return base


@pytest.fixture
def other_member(app):
    from model.user import User
    with app.app_context():
        if not User.query.filter_by(_uid='calendar-other').first():
            User(name='Other', uid='calendar-other', password=PASSWORD).create()
    return 'calendar-other'


def test_anonymous_cannot_read_or_add(app):
    anonymous = login(app, None)
    assert anonymous.get(URL).status_code == 401
    assert anonymous.post(URL, json=_event()).status_code == 401


def test_member_adds_and_everyone_sees_it(app):
    made = login(app, MEMBER).post(URL, json=_event(title='Team lunch', location='Kitchen'))
    assert made.status_code == 201
    body = made.get_json()
    assert body['title'] == 'Team lunch' and body['created_by'] == MEMBER and body['can_edit'] is True
    listed = login(app, STAFF).get(URL + '?start=2026-12-01&end=2026-12-02').get_json()['events']
    assert any(e['id'] == body['id'] and e['location'] == 'Kitchen' for e in listed)


def test_range_returns_only_overlapping_events(app):
    member = login(app, MEMBER)
    inside = member.post(URL, json=_event(title='In range', start='2027-03-10T09:00', end='2027-03-10T10:00')).get_json()
    outside = member.post(URL, json=_event(title='Out of range', start='2027-06-01', end='2027-06-02', all_day=True)).get_json()
    spans = member.post(URL, json=_event(title='Spans', start='2027-03-01', end='2027-03-31', all_day=True)).get_json()
    point = member.post(URL, json={'title': 'No end', 'start': '2027-03-12T08:00'}).get_json()
    ids = {e['id'] for e in member.get(URL + '?start=2027-03-09&end=2027-03-13').get_json()['events']}
    assert {inside['id'], spans['id'], point['id']} <= ids
    assert outside['id'] not in ids


@pytest.mark.parametrize('body,fragment', [
    ({'start': '2026-12-01'}, 'title'),
    ({'title': '  ', 'start': '2026-12-01'}, 'title'),
    ({'title': 'x' * 121, 'start': '2026-12-01'}, 'title'),
    ({'title': 'Planning'}, 'start'),
    ({'title': 'Planning', 'start': 'next tuesday'}, 'start'),
    ({'title': 'Planning', 'start': '2026-12-02', 'end': '2026-12-01'}, 'before'),
    ({'title': 'Planning', 'start': '2026-12-01', 'end': 'soon'}, 'end'),
    ({'title': 'Planning', 'start': '2026-12-01', 'all_day': 'yes'}, 'all_day'),
    ({'title': 'Planning', 'start': '2026-12-01', 'description': 'x' * 2001}, 'description'),
])
def test_bad_events_are_refused(app, body, fragment):
    r = login(app, MEMBER).post(URL, json=body)
    assert r.status_code == 400 and fragment in r.get_json()['message']


def test_body_must_be_an_object(app):
    assert login(app, MEMBER).post(URL, json=['nope']).status_code == 400


def test_range_limits(app):
    member = login(app, MEMBER)
    assert member.get(URL + '?start=2026-12-02&end=2026-12-01').status_code == 400
    assert member.get(URL + '?start=2026-01-01&end=2028-01-01').status_code == 400


def test_only_the_author_staff_or_admin_may_change_an_event(app, other_member):
    from model.user import User
    event = login(app, MEMBER).post(URL, json=_event(title='Mine')).get_json()
    one = f"{URL}/{event['id']}"
    from conftest import login as sign_in
    stranger = app.test_client()
    assert stranger.post('/login', data={'username': other_member, 'password': PASSWORD}).status_code == 302
    assert stranger.put(one, json={'title': 'Hijacked'}).status_code == 403
    assert stranger.delete(one).status_code == 403
    seen = stranger.get(URL + '?start=2026-12-01&end=2026-12-02').get_json()['events']
    assert next(e for e in seen if e['id'] == event['id'])['can_edit'] is False

    assert login(app, MEMBER).put(one, json={'title': 'Renamed'}).get_json()['title'] == 'Renamed'
    assert login(app, STAFF).put(one, json={'location': 'Room 2'}).get_json()['location'] == 'Room 2'
    assert login(app, ADMIN).put(one, json={'description': 'Agenda'}).status_code == 200
    assert login(app, MEMBER).put(one, json={'end': '2026-11-30T09:00'}).status_code == 400   # ends before it starts


def test_delete_and_missing(app):
    member = login(app, MEMBER)
    event = member.post(URL, json=_event(title='Temporary')).get_json()
    assert member.delete(f"{URL}/{event['id']}").status_code == 200
    assert member.delete(f"{URL}/{event['id']}").status_code == 404
    assert member.put(f"{URL}/999999", json={'title': 'x'}).status_code == 404
