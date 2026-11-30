"""Resume API: every member keeps one resume, and anyone signed in can read it.

    GET    /api/resume            signed in: my resume (empty if I have not written one)
    PUT    /api/resume            signed in: save my resume (the whole document)
    DELETE /api/resume            signed in: delete my resume
    GET    /api/resume/people     signed in: who has a resume, with their headline
    GET    /api/resume/<uid>      signed in: someone's resume

A resume has: headline, summary, location, skills (list of words), experience (role, company, start, end,
details), education (school, degree, start, end) and links (label, https:// address).
"""
from flask import Blueprint, g, request
from flask_restful import Api, Resource

from __init__ import db
from api.authorize import token_required
from model.resume import Resume, empty_resume
from model.user import User

resume_api = Blueprint('resume_api', __name__, url_prefix='/api/resume')
api = Api(resume_api)

LIMITS = {'headline': 120, 'summary': 1500, 'location': 80}
MAX_ITEMS = {'skills': 30, 'experience': 20, 'education': 10, 'links': 8}
ENTRY_FIELDS = {
    'experience': {'role': 100, 'company': 100, 'start': 20, 'end': 20, 'details': 600},
    'education': {'school': 100, 'degree': 100, 'start': 20, 'end': 20},
    'links': {'label': 40, 'url': 300},
}
REQUIRED = {'experience': ('role',), 'education': ('school',), 'links': ('label', 'url')}
SKILL_MAX = 40


def _text(value, limit, label):
    if value is None:
        return '', None
    if not isinstance(value, str):
        return None, f'{label} must be text'
    value = value.strip()
    if len(value) > limit:
        return None, f'{label} is at most {limit} characters'
    return value, None


def _safe_link(url):
    return url.lower().startswith(('https://', 'http://')) and ' ' not in url


def _clean(body):
    """Check a whole resume. Returns (fields, error). Unknown keys are ignored; missing ones become empty."""
    if not isinstance(body, dict):
        return None, 'Request body must be a JSON object'
    out = {}
    for key, limit in LIMITS.items():
        value, error = _text(body.get(key), limit, key)
        if error:
            return None, error
        out[key] = value

    skills = body.get('skills') or []
    if not isinstance(skills, list) or len(skills) > MAX_ITEMS['skills']:
        return None, f"skills must be a list of at most {MAX_ITEMS['skills']}"
    cleaned = []
    for item in skills:
        value, error = _text(item, SKILL_MAX, 'a skill')
        if error:
            return None, error
        if value and value.lower() not in [s.lower() for s in cleaned]:
            cleaned.append(value)
    out['skills'] = cleaned

    for key, fields in ENTRY_FIELDS.items():
        items = body.get(key) or []
        if not isinstance(items, list) or len(items) > MAX_ITEMS[key]:
            return None, f'{key} must be a list of at most {MAX_ITEMS[key]}'
        rows = []
        for item in items:
            if not isinstance(item, dict):
                return None, f'each entry in {key} must be an object'
            row = {}
            for name, limit in fields.items():
                value, error = _text(item.get(name), limit, f'{key} {name}')
                if error:
                    return None, error
                row[name] = value
            if not any(row.values()):
                continue                                  # an empty row from the form is just dropped
            if any(not row[name] for name in REQUIRED[key]):
                return None, f"each entry in {key} needs: {', '.join(REQUIRED[key])}"
            if key == 'links' and not _safe_link(row['url']):
                return None, 'a link must start with https:// or http://'
            rows.append(row)
        out[key] = rows
    return out, None


class ResumeAPI:
    class _Mine(Resource):
        @token_required()
        def get(self):
            user = g.current_user
            return (user.resume.read() if user.resume else empty_resume(user)), 200

        @token_required()
        def put(self):
            fields, error = _clean(request.get_json(silent=True))
            if error:
                return {'message': error}, 400
            user = g.current_user
            resume = user.resume or Resume(user_id=user.id)
            for key, value in fields.items():
                setattr(resume, key, value)
            db.session.add(resume)
            db.session.commit()
            return resume.read(), 200

        @token_required()
        def delete(self):
            resume = g.current_user.resume
            if resume is None:
                return {'message': 'You have no resume to delete'}, 404
            db.session.delete(resume)
            db.session.commit()
            return {'message': 'Resume deleted'}, 200

    class _People(Resource):
        @token_required()
        def get(self):
            rows = (Resume.query.join(User, Resume.user_id == User.id)
                    .filter(db.or_(Resume.headline != '', Resume.summary != ''))
                    .order_by(User._name.asc()).all())
            return {'people': [{'uid': r.user.uid, 'name': r.user.name, 'headline': r.headline, 'location': r.location}
                               for r in rows]}, 200

    class _One(Resource):
        @token_required()
        def get(self, uid):
            user = User.query.filter_by(_uid=uid).first()
            if user is None or user.resume is None:
                return {'message': 'No resume found'}, 404
            return user.resume.read(), 200


api.add_resource(ResumeAPI._Mine, '')
api.add_resource(ResumeAPI._People, '/people')
api.add_resource(ResumeAPI._One, '/<string:uid>')
