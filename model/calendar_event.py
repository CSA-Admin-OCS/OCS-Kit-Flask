"""Calendar events for the Calendar feature.

Times are stored as entered, with no time zone ("floating" times: 09:00 means 09:00 wherever you are),
which is what a team calendar of meetings and deadlines wants. An all-day event keeps only its dates.
"""
from __init__ import db
from model.clock import utc_now

TITLE_MAX = 120
TEXT_MAX = 2000
PLACE_MAX = 120


class CalendarEvent(db.Model):
    __tablename__ = 'calendar_events'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(TITLE_MAX), nullable=False)
    description = db.Column(db.Text, nullable=False, default='')
    location = db.Column(db.String(PLACE_MAX), nullable=False, default='')
    start = db.Column(db.DateTime, nullable=False, index=True)
    end = db.Column(db.DateTime, nullable=True)
    all_day = db.Column(db.Boolean, nullable=False, default=False)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)   # emptied if the user is deleted
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    creator = db.relationship('User', backref=db.backref('calendar_events'))

    def read(self, viewer=None):
        """The event as JSON. can_edit says whether `viewer` may change or delete it."""
        return {
            'id': self.id,
            'title': self.title,
            'description': self.description,
            'location': self.location,
            'start': self.start.isoformat(),
            'end': self.end.isoformat() if self.end else None,
            'all_day': self.all_day,
            'created_by': self.creator.uid if self.creator else None,
            'created_by_name': self.creator.name if self.creator else None,
            'can_edit': can_edit(self, viewer),
        }


def can_edit(event, user):
    """The person who made an event, and anyone who runs the site (staff and admins), may change it."""
    if user is None:
        return False
    return event.created_by == user.id or user.is_admin() or user.is_teacher()
