"""A person who has a resume, calendar events and usage rows can still be deleted (foreign keys enforced, as MySQL
does in production): the resume and usage rows go with them, and their events stay on the calendar with no author."""
import pytest
from sqlalchemy import event

from conftest import ADMIN, PASSWORD, login


@pytest.fixture
def foreign_keys(app):
    from __init__ import db

    def on(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    with app.app_context():
        event.listen(db.engine, 'connect', on)
        db.engine.dispose()
        yield
        event.remove(db.engine, 'connect', on)
        db.engine.dispose()


def test_deleting_a_user_with_business_records(app, foreign_keys):
    from __init__ import db
    from model.calendar_event import CalendarEvent
    from model.resume import Resume
    from model.usage_event import UsageEvent
    from model.user import User
    with app.app_context():
        User(name='Leaving', uid='leaving-person', password=PASSWORD).create()
    person = app.test_client()
    assert person.post('/login', data={'username': 'leaving-person', 'password': PASSWORD}).status_code == 302
    assert person.put('/api/resume', json={'headline': 'Soon gone'}).status_code == 200
    assert person.post('/api/usage/track', json={'path': '/business/'}).status_code == 200
    made = person.post('/api/calendar/events', json={'title': 'Farewell', 'start': '2027-01-05T15:00'}).get_json()

    with app.app_context():
        user_id = User.query.filter_by(_uid='leaving-person').first().id
    response = login(app, ADMIN).delete('/api/user', json={'uid': 'leaving-person'})
    assert response.status_code == 200, response.get_data(as_text=True)

    with app.app_context():
        assert User.query.filter_by(_uid='leaving-person').first() is None
        assert Resume.query.filter_by(user_id=user_id).count() == 0
        assert UsageEvent.query.filter_by(user_id=user_id).count() == 0
        kept = db.session.get(CalendarEvent, made['id'])
        assert kept is not None and kept.created_by is None
