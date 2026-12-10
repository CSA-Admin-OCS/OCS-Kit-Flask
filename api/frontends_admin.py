"""The Frontends page and API for admins: one backend, a kit for each website and account (frontend_kits.py).

GET /frontends/              admin page
GET /api/frontends           admin: whether the rules are on, the addresses, the account counts, the rules, the changes
PUT /api/frontends           admin: {"enforcing": true|false}
PUT /api/frontends/origin    admin: {"origin": "https://school.example.org", "kit": "education"}; kit null forgets it
PUT /api/frontends/account   admin: {"uid": "ada", "kit": "education"} (null takes it away), or
                                    {"unassigned": true, "kit": "education"} for every account that has none
PUT /api/frontends/rule      admin: {"kit": "website", "request": "GET /api/user", "level": "staff"|"closed"|null}
GET /api/frontends/preview   admin: ?origin=https://school.example.org&uid=ada: what that website and account would get,
                                    whether the rules are on yet or not

Changes apply on the next request in every worker, and each is logged with who made it. These requests are pinned in
permissions.json, so no rule can lock the page away. A change that cannot be saved answers 503.
"""
from flask import Blueprint, current_app, g, jsonify, render_template, request
from sqlalchemy.exc import SQLAlchemyError

import cors
import features
import frontend_kits
import permissions
import roles
from __init__ import db
from api.authorize import admin_page_required, token_required
from model import frontend_kit
from model.user import User

frontends_admin = Blueprint('frontends_admin', __name__)

RULE_LEVELS = ('member', 'staff', 'admin', frontend_kits.CLOSED)


@frontends_admin.errorhandler(SQLAlchemyError)
def _not_saved(e):
    db.session.rollback()
    current_app.logger.error(f'frontend kits: could not be saved or read: {e!r}')
    return jsonify({'message': 'The frontend rules could not be saved or read. If this release was just installed, run '
                               'python scripts/db_upgrade.py; otherwise try again when the database recovers.'}), 503


def _cors_allows(origin):
    return cors.allows(origin, cors.effective_entries())


def _payload():
    frontend_kits.forget_saved()
    held = dict(db.session.query(User.kit, db.func.count(User.id)).group_by(User.kit).all())
    kits = frontend_kits.kits()
    admins = User.query.filter(User._role.in_([r['name'] for r in roles.all_roles() if r['tier'] == 1])).count()
    return {
        'enforcing': frontend_kit.read_enforcing(),
        'kits': kits,
        'frontends': [{'origin': origin, 'kit': kit, 'cors_allowed': _cors_allows(origin)}
                      for origin, kit in sorted(frontend_kit.read_origins().items())],
        'cors_origins': [o for o in cors.effective_entries() if not cors.is_pattern(o)],
        'accounts': {'assigned': {kit: held.get(kit, 0) for kit in kits},
                     'unassigned': sum(count for kit, count in held.items() if kit not in kits), 'admins': admins},
        'rules': [{'kit': kit, 'request': line, 'level': level}
                  for (kit, line), level in sorted(frontend_kit.read_rules().items())],
        'requests': [{'request': line, 'level': level} for line, level in sorted(permissions.policy().items())
                     if line not in permissions.pinned()],
        'rule_levels': list(RULE_LEVELS),
        'recent_changes': frontend_kit.recent_changes(),
    }


def _body(*needed):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or any(name not in body for name in needed):
        raise ValueError(f'Send a JSON object with {" and ".join(needed)}')
    return body


def _kit(value, may_be_none=True):
    if value is None and may_be_none:
        return None
    value = features.kit_id(value)
    if value not in frontend_kits.kits():
        raise ValueError(f'kit must be one of: {", ".join(frontend_kits.kits())}')
    return value


def _saved(detail):
    actor = g.current_user.uid
    frontend_kit.log(detail, actor)
    db.session.commit()
    current_app.logger.warning(f'frontend kits: {actor} {detail}')
    return jsonify(_payload())


@frontends_admin.route('/frontends/')
@admin_page_required
def page():
    return render_template('frontends.html')


@frontends_admin.route('/api/frontends', methods=['GET'])
@token_required(roles.admin_role())
def get_frontends():
    return jsonify(_payload())


@frontends_admin.route('/api/frontends', methods=['PUT'])
@token_required(roles.admin_role())
def put_enforcing():
    try:
        on = _body('enforcing')['enforcing']
        if not isinstance(on, bool):
            raise ValueError('enforcing must be true or false')
    except ValueError as e:
        return jsonify({'message': str(e)}), 400
    frontend_kit.save_enforcing(on)
    return _saved('turned per-frontend kits ' + ('on' if on else 'off'))


@frontends_admin.route('/api/frontends/origin', methods=['PUT'])
@token_required(roles.admin_role())
def put_origin():
    try:
        body = _body('origin', 'kit')
        origin = cors.normalize_origin(body['origin'])
        kit = _kit(body['kit'])
    except ValueError as e:
        return jsonify({'message': str(e)}), 400
    frontend_kit.save_origin(origin, kit)
    return _saved(f'gave {origin} the {kit} kit' if kit else f'removed the kit of {origin}')


@frontends_admin.route('/api/frontends/account', methods=['PUT'])
@token_required(roles.admin_role())
def put_account():
    try:
        body = _body('kit')
        if body.get('unassigned') is True:
            kit = _kit(body['kit'], may_be_none=False)
            changed = User.query.filter(db.or_(User.kit.is_(None), User.kit.notin_(list(frontend_kits.kits())))) \
                .update({User.kit: kit}, synchronize_session=False)
            return _saved(f'gave {changed} accounts without a kit the {kit} kit')
        kit = _kit(body['kit'])
        user = User.query.filter_by(_uid=body.get('uid')).first() if isinstance(body.get('uid'), str) else None
    except ValueError as e:
        return jsonify({'message': str(e)}), 400
    if user is None:
        return jsonify({'message': f'There is no account {body.get("uid")!r}'}), 404
    user.kit = kit
    return _saved(f'gave the account {user.uid} the {kit} kit' if kit else f'removed the kit of the account {user.uid}')


@frontends_admin.route('/api/frontends/rule', methods=['PUT'])
@token_required(roles.admin_role())
def put_rule():
    try:
        body = _body('kit', 'request', 'level')
        kit = _kit(body['kit'], may_be_none=False)
        line, level = body['request'], body['level']
        if level is not None:
            if line not in permissions.policy():
                raise ValueError(f'{line!r} is not a request in permissions.json')
            if line in permissions.pinned():
                raise ValueError(f'{line} is pinned: no rule can change it')
            if level not in RULE_LEVELS:
                raise ValueError(f'level must be one of: {", ".join(RULE_LEVELS)}, or null to remove the rule')
    except ValueError as e:
        return jsonify({'message': str(e)}), 400
    frontend_kit.save_rule(kit, line, level)
    return _saved(f'set {line} to {level} for the {kit} kit' if level else f'removed the {kit} rule for {line}')


@frontends_admin.route('/api/frontends/preview', methods=['GET'])
@token_required(roles.admin_role())
def get_preview():
    """What a caller would get: from `origin` (a website address, or none for a script) and `uid` (an account, or none)."""
    origin, uid = request.args.get('origin', '').strip(), request.args.get('uid', '').strip()
    try:
        origin = cors.normalize_origin(origin) if origin else ''
    except ValueError as e:
        return jsonify({'message': str(e)}), 400
    user = User.query.filter_by(_uid=uid).first() if uid else None
    if uid and user is None:
        return jsonify({'message': f'There is no account {uid!r}'}), 404
    known, rules = frontend_kit.read_origins(), frontend_kit.read_rules()
    limited_by = frontend_kits.limiting_kits(origin, user, known)
    kit, recognized = frontend_kits.kit_of_origin(origin, known)
    backend = [fid for fid in features.feature_ids() if fid in set(features.enabled_features())]
    reach = backend if not limited_by else [fid for fid in backend if fid in frontend_kits.features_within(limited_by)]
    return jsonify({
        'enforcing': frontend_kit.read_enforcing(),
        'website': {'address': origin or None, 'kit': kit, 'recognized': recognized},
        'account': None if user is None else {'uid': user.uid, 'kit': user.kit if user.kit in frontend_kits.kits() else None},
        'not_limited': user is not None and not limited_by,
        'limited_by': limited_by,
        'features': reach,
        'features_lost': [fid for fid in backend if fid not in reach],
        'rules': [{'kit': kit_id, 'request': line, 'level': level} for (kit_id, line), level in sorted(rules.items())
                  if kit_id in limited_by],
    })
