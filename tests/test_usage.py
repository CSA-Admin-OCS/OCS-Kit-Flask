"""Usage API: signed-in users record the pages they open; staff and admins read the totals."""
import pytest

from conftest import ADMIN, MEMBER, STAFF, login

TRACK = '/api/usage/track'
SUMMARY = '/api/usage/summary'


@pytest.fixture(autouse=True)
def empty(app):
    from __init__ import db
    from model.usage_event import UsageEvent
    with app.app_context():
        UsageEvent.query.delete()
        db.session.commit()


def test_anonymous_cannot_track_or_read(app):
    anonymous = login(app, None)
    assert anonymous.post(TRACK, json={'path': '/x/'}).status_code == 401
    assert anonymous.get(SUMMARY).status_code == 401


def test_members_cannot_read_the_summary(app):
    assert login(app, MEMBER).get(SUMMARY).status_code == 403


def test_tracking_counts_and_the_summary_adds_it_up(app):
    member, staff = login(app, MEMBER), login(app, STAFF)
    assert member.post(TRACK, json={'path': '/business/posts/'}).get_json() == {'recorded': True}
    assert member.post(TRACK, json={'path': '/business/posts/?utm=1#top'}).get_json() == {'recorded': False}   # same page, same minute
    assert member.post(TRACK, json={'path': '/business/profile/'}).get_json() == {'recorded': True}
    assert staff.post(TRACK, json={'path': '/business/posts/'}).get_json() == {'recorded': True}

    summary = login(app, ADMIN).get(SUMMARY + '?days=7').get_json()
    assert summary['days'] == 7 and summary['total_views'] == 3 and summary['active_people'] == 2
    assert len(summary['daily']) == 7 and summary['daily'][-1] == {'date': summary['daily'][-1]['date'], 'views': 3, 'people': 2}
    assert summary['top_pages'][0] == {'path': '/business/posts/', 'views': 2}
    assert {p['uid'] for p in summary['most_active']} == {MEMBER, STAFF}


@pytest.mark.parametrize('body', [None, {}, {'path': 5}, {'path': 'business'}, {'path': '//evil.example/'}, {'path': '/' + 'a' * 200}])
def test_bad_paths_are_refused(app, body):
    assert login(app, MEMBER).post(TRACK, json=body).status_code == 400


def test_days_are_limited_and_checked(app):
    admin = login(app, ADMIN)
    assert admin.get(SUMMARY + '?days=500').get_json()['days'] == 90
    assert admin.get(SUMMARY + '?days=0').get_json()['days'] == 1
    assert admin.get(SUMMARY + '?days=many').status_code == 400
