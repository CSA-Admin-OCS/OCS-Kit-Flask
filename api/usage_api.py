"""Usage API: how the site is used, for the Analytics feature.

    POST /api/usage/track              signed in: record that the user opened a page   body: {"path": "/business/posts/"}
    GET  /api/usage/summary?days=14    staff or admin: totals, a day-by-day series, top pages and most active people

Only the page path and the user are kept (see model/usage_event.py). Opening the same page again within a
minute is counted once, so a refresh or a back-button does not inflate the numbers.
"""
from datetime import datetime, timedelta

from flask import Blueprint, g, request
from flask_restful import Api, Resource
from sqlalchemy import func

from __init__ import db
from api.authorize import token_required
from model.clock import utc_now
from model.usage_event import UsageEvent, PATH_MAX
from model.user import User

usage_api = Blueprint('usage_api', __name__, url_prefix='/api/usage')
api = Api(usage_api)

DEDUPE_SECONDS = 60
MAX_DAYS = 90


def _clean_path(value):
    """A site path like /business/posts/, or None. Drops any query string or fragment."""
    if not isinstance(value, str):
        return None
    path = value.split('?', 1)[0].split('#', 1)[0].strip()
    if not path.startswith('/') or path.startswith('//') or len(path) > PATH_MAX:
        return None
    return path


class UsageAPI:
    class _Track(Resource):
        @token_required()
        def post(self):
            body = request.get_json(silent=True)
            path = _clean_path(body.get('path') if isinstance(body, dict) else None)
            if path is None:
                return {'message': 'path must be a site path such as /business/posts/'}, 400
            user = g.current_user
            recent = utc_now() - timedelta(seconds=DEDUPE_SECONDS)
            seen = (UsageEvent.query.filter_by(user_id=user.id, path=path)
                    .filter(UsageEvent.created_at >= recent).first())
            if seen is None:
                db.session.add(UsageEvent(user_id=user.id, path=path))
                db.session.commit()
            return {'recorded': seen is None}, 200

    class _Summary(Resource):
        @token_required()
        def get(self):
            user = g.current_user
            if not (user.is_admin() or user.is_teacher()):
                return {'message': 'Only staff and admins can see usage'}, 403
            try:
                days = int(request.args.get('days', 14))
            except ValueError:
                return {'message': 'days must be a number'}, 400
            days = max(1, min(days, MAX_DAYS))
            today = utc_now().date()
            first = today - timedelta(days=days - 1)
            since = datetime.combine(first, datetime.min.time())
            rows = UsageEvent.query.filter(UsageEvent.created_at >= since)

            per_day = {}
            for day, views, people in (db.session.query(func.date(UsageEvent.created_at), func.count(UsageEvent.id),
                                                       func.count(func.distinct(UsageEvent.user_id)))
                                       .filter(UsageEvent.created_at >= since)
                                       .group_by(func.date(UsageEvent.created_at)).all()):
                per_day[str(day)] = (views, people)
            series = []
            for offset in range(days):
                key = str(first + timedelta(days=offset))
                views, people = per_day.get(key, (0, 0))
                series.append({'date': key, 'views': views, 'people': people})

            top_pages = (db.session.query(UsageEvent.path, func.count(UsageEvent.id).label('n'))
                         .filter(UsageEvent.created_at >= since)
                         .group_by(UsageEvent.path).order_by(func.count(UsageEvent.id).desc(), UsageEvent.path).limit(8).all())
            top_people = (db.session.query(UsageEvent.user_id, func.count(UsageEvent.id).label('n'))
                          .filter(UsageEvent.created_at >= since)
                          .group_by(UsageEvent.user_id).order_by(func.count(UsageEvent.id).desc()).limit(5).all())
            names = {u.id: u for u in User.query.filter(User.id.in_([uid for uid, _ in top_people])).all()}
            return {
                'days': days,
                'total_views': rows.count(),
                'active_people': db.session.query(func.count(func.distinct(UsageEvent.user_id)))
                                   .filter(UsageEvent.created_at >= since).scalar() or 0,
                'daily': series,
                'top_pages': [{'path': p, 'views': n} for p, n in top_pages],
                'most_active': [{'uid': names[uid].uid, 'name': names[uid].name, 'views': n}
                                for uid, n in top_people if uid in names],
            }, 200


api.add_resource(UsageAPI._Track, '/track')
api.add_resource(UsageAPI._Summary, '/summary')
