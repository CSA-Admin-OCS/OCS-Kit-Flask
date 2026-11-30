"""One row per page a signed-in user opens: who, which page and when. Feeds the usage view of Analytics.

Only the page path (never the query string or anything typed on it) and the user are stored.
"""
from __init__ import db
from model.clock import utc_now

PATH_MAX = 200


class UsageEvent(db.Model):
    __tablename__ = 'usage_events'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    path = db.Column(db.String(PATH_MAX), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now, index=True)

    user = db.relationship('User', backref=db.backref('usage_events', cascade='all, delete-orphan'))
