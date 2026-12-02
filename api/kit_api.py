"""Kit and feature management API (same contract as the Spring backend).

GET    /api/kit                         public: kit, enabled features, role labels, signup role; under per-frontend
                                         kits (frontend_kits.py) those of the website asking
GET    /api/kit/admin                   admin: + per-feature source, setup guide, readiness
PUT    /api/kit/admin/features          admin: {"features": {"<id>": true|false}} sets overrides
DELETE /api/kit/admin/features/<id>     admin: clears an override (the kit decides again)
PUT    /api/kit/admin/kit               admin: {"kit": "<id>"} applies a preset, clears all overrides
DELETE /api/kit/admin/kit               admin: forgets the stored kit and overrides (back to env)
GET    /api/kit/brand                   public: the site's brand (name, tagline, hero_text, logo_url,
                                        hero_image_url), '' where not set (model/brand_setting.py)
PUT    /api/kit/admin/brand             admin: sets any of those fields ('' clears one); returns the brand
DELETE /api/kit/admin/brand             admin: back to unbranded; returns the empty brand

A kit switch never changes accounts or data: only labels and which features answer.
Only the admin role may change features (catalog 'feature_management'); staff and members
get 403, anonymous callers 401. Setting values are never returned, only whether each is set.
A change that cannot be saved, or made while the stored state is unreadable, answers 503.
"""
from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

import features
import frontend_kits
import roles
from __init__ import db
from api.authorize import token_required
from model import brand_setting, feature_override, role_setting

kit_api = Blueprint('kit_api', __name__, url_prefix='/api')


@kit_api.errorhandler(features.FeatureStateUnavailable)
def _state_unavailable(e):
    return jsonify({'message': str(e)}), 503


@kit_api.errorhandler(SQLAlchemyError)
def _not_saved(e):
    db.session.rollback()
    current_app.logger.error(f"features: a change could not be saved: {e!r}")
    return jsonify({'message': 'The change could not be saved. Try again when the database recovers.'}), 503


def _admin_payload():
    info = features.admin_info(current_app.config)
    info['recent_changes'] = feature_override.recent_changes()
    return info


def _as_this_frontend(info):
    """Under per-frontend kits, tell each website its own kit and role names (the features are already narrowed)."""
    try:
        if not frontend_kits.saved()[0]:
            return info
        kit, recognized = frontend_kits.frontend_of_request()
    except Exception:
        return info   # the features are already down to core, and the failure is logged
    preset = features.load_catalog()['kits'][kit]
    renamed = role_setting.read_settings()
    labels = {rid: {'label': (renamed.get(roles.flask_role(rid)) or {}).get('label') or preset['roles'][rid]['label']}
              for rid in roles.ROLE_IDS}
    info.update(kit=kit, kit_name=preset['name'], roles={**info['roles'], **labels},
                frontend={'kit': kit, 'recognized': recognized})
    return info


@kit_api.route('/kit', methods=['GET'])
def get_kit():
    response = jsonify(_as_this_frontend(features.kit_info()))
    response.vary.add('Origin')   # the answer can differ between websites
    return response


@kit_api.route('/kit/admin', methods=['GET'])
@token_required(roles.admin_role())
def get_kit_admin():
    return jsonify(_admin_payload())


@kit_api.route('/kit/admin/features', methods=['PUT'])
@token_required(roles.admin_role())
def put_kit_features():
    body = request.get_json(silent=True)
    try:
        feature_override.set_overrides(body.get('features') if isinstance(body, dict) else None,
                                       g.current_user.uid)
    except ValueError as e:
        return jsonify({'message': str(e)}), 400
    return jsonify(_admin_payload())


@kit_api.route('/kit/admin/features/<feature_id>', methods=['DELETE'])
@token_required(roles.admin_role())
def delete_kit_feature_override(feature_id):
    try:
        feature_override.clear_override(feature_id, g.current_user.uid)
    except ValueError as e:
        return jsonify({'message': str(e)}), 400
    return jsonify(_admin_payload())


@kit_api.route('/kit/admin/kit', methods=['PUT'])
@token_required(roles.admin_role())
def put_kit():
    body = request.get_json(silent=True)
    try:
        feature_override.apply_kit(body.get('kit') if isinstance(body, dict) else None, g.current_user.uid)
    except ValueError as e:
        return jsonify({'message': str(e)}), 400
    return jsonify(_admin_payload())


@kit_api.route('/kit/admin/kit', methods=['DELETE'])
@token_required(roles.admin_role())
def delete_kit():
    feature_override.forget_kit(g.current_user.uid)
    return jsonify(_admin_payload())


# --- the site's brand (the Business site's name, logo and welcome text) -----------------------

@kit_api.route('/kit/brand', methods=['GET'])
def get_brand():
    return jsonify(brand_setting.read_brand())


@kit_api.route('/kit/admin/brand', methods=['PUT'])
@token_required(roles.admin_role())
def put_brand():
    changes, problem = brand_setting.validate(request.get_json(silent=True))
    if problem:
        return jsonify({'message': problem}), 400
    return jsonify(brand_setting.save_brand(changes, g.current_user.uid))


@kit_api.route('/kit/admin/brand', methods=['DELETE'])
@token_required(roles.admin_role())
def delete_brand():
    return jsonify(brand_setting.clear_brand())
