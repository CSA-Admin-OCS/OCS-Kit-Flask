"""Calendar API: a shared team calendar.

    GET    /api/calendar/events?start=YYYY-MM-DD&end=YYYY-MM-DD   signed in: events overlapping the range
    POST   /api/calendar/events                                    signed in: add an event
    PUT    /api/calendar/events/<id>                               its author, staff or an admin
    DELETE /api/calendar/events/<id>                               its author, staff or an admin

Everyone signed in can see every event and add their own. Dates are ISO 8601 (2026-12-01 or 2026-12-01T09:30).
"""
from datetime import datetime, timedelta

from flask import Blueprint, g, request
from flask_restful import Api, Resource

from __init__ import db
from api.authorize import token_required
from model.clock import utc_now
from model.calendar_event import CalendarEvent, TITLE_MAX, TEXT_MAX, PLACE_MAX, can_edit

calendar_api = Blueprint('calendar_api', __name__, url_prefix='/api/calendar')
api = Api(calendar_api)

MAX_RANGE_DAYS = 400   # one request never pulls more than about a year


def _when(value):
    """Parse an ISO date or date-time into a naive datetime, or None when it is not one."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith('Z'):
        text = text[:-1]
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _clean(body, partial=False):
    """Validate a request body. Returns (fields, error); partial lets an update leave fields out."""
    if not isinstance(body, dict):
        return None, 'Request body must be a JSON object'
    out = {}
    if 'title' in body or not partial:
        title = body.get('title')
        if not isinstance(title, str) or not title.strip():
            return None, 'title is required'
        if len(title.strip()) > TITLE_MAX:
            return None, f'title is at most {TITLE_MAX} characters'
        out['title'] = title.strip()
    for key, limit in (('description', TEXT_MAX), ('location', PLACE_MAX)):
        if key in body:
            value = body.get(key) or ''
            if not isinstance(value, str) or len(value) > limit:
                return None, f'{key} must be text of at most {limit} characters'
            out[key] = value.strip()
    if 'start' in body or not partial:
        start = _when(body.get('start'))
        if start is None:
            return None, 'start must be an ISO date or date-time'
        out['start'] = start
    if 'end' in body:
        raw = body.get('end')
        end = None if raw in (None, '') else _when(raw)
        if raw not in (None, '') and end is None:
            return None, 'end must be an ISO date or date-time'
        out['end'] = end
    if 'all_day' in body:
        if not isinstance(body.get('all_day'), bool):
            return None, 'all_day must be true or false'
        out['all_day'] = body['all_day']
    return out, None


class CalendarAPI:
    class _Events(Resource):
        @token_required()
        def get(self):
            start = _when(request.args.get('start')) or utc_now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=31)
            end = _when(request.args.get('end')) or start + timedelta(days=93)
            if end < start:
                return {'message': 'end is before start'}, 400
            if (end - start).days > MAX_RANGE_DAYS:
                return {'message': f'Ask for at most {MAX_RANGE_DAYS} days at a time'}, 400
            # an event overlaps the range if it starts before the range ends and finishes after it starts
            rows = (CalendarEvent.query
                    .filter(CalendarEvent.start <= end)
                    .filter(db.or_(CalendarEvent.end.is_(None), CalendarEvent.end >= start))
                    .filter(db.or_(CalendarEvent.end.isnot(None), CalendarEvent.start >= start))
                    .order_by(CalendarEvent.start.asc(), CalendarEvent.id.asc())
                    .all())
            return {'events': [e.read(g.current_user) for e in rows]}, 200

        @token_required()
        def post(self):
            fields, error = _clean(request.get_json(silent=True))
            if error:
                return {'message': error}, 400
            if fields.get('end') and fields['end'] < fields['start']:
                return {'message': 'end is before start'}, 400
            event = CalendarEvent(created_by=g.current_user.id, **fields)
            db.session.add(event)
            db.session.commit()
            return event.read(g.current_user), 201

    class _Event(Resource):
        @staticmethod
        def _find(event_id):
            event = db.session.get(CalendarEvent, event_id)
            if event is None:
                return None, ({'message': 'Event not found'}, 404)
            if not can_edit(event, g.current_user):
                return None, ({'message': 'Only its author, staff or an admin can change this event'}, 403)
            return event, None

        @token_required()
        def put(self, event_id):
            event, problem = self._find(event_id)
            if problem:
                return problem
            fields, error = _clean(request.get_json(silent=True), partial=True)
            if error:
                return {'message': error}, 400
            for key, value in fields.items():
                setattr(event, key, value)
            if event.end and event.end < event.start:
                db.session.rollback()
                return {'message': 'end is before start'}, 400
            db.session.commit()
            return event.read(g.current_user), 200

        @token_required()
        def delete(self, event_id):
            event, problem = self._find(event_id)
            if problem:
                return problem
            db.session.delete(event)
            db.session.commit()
            return {'message': 'Event deleted'}, 200


api.add_resource(CalendarAPI._Events, '/events')
api.add_resource(CalendarAPI._Event, '/events/<int:event_id>')
