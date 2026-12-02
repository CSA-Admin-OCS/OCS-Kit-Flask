"""The site's brand, set by an admin from the Branding page: the organization's name, tagline, welcome text, logo and hero
image. The Business site shows it on its home page and in its navigation; until a field is set the site shows its own
placeholder.

At most one row holds it, as JSON text. GET /api/kit/brand reads it (public: the home page shows it to everyone);
PUT and DELETE /api/kit/admin/brand change it (admin only). See api/kit_api.py.
"""
import json
from datetime import datetime, timezone

from __init__ import db
from model.feature_override import _read_rows

ROW_ID = 1  # brand_setting holds at most this one row

# Every field, with the longest value accepted. A field that is not set reads as ''.
FIELDS = {
    'name': 80,             # the organization's name
    'tagline': 160,         # the home page's headline
    'hero_text': 600,       # the home page's welcome text
    'logo_url': 500,        # https://... or a path on the site (/images/logo.png)
    'hero_image_url': 500,
}
URL_FIELDS = ('logo_url', 'hero_image_url')


class BrandSetting(db.Model):
    __tablename__ = 'brand_setting'

    id = db.Column(db.Integer, primary_key=True)
    brand = db.Column(db.Text, nullable=False)  # JSON object: the fields that are set
    updated_by = db.Column(db.String(255), nullable=True)  # uid of the admin
    updated_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))


def ensure_tables():
    """Create the table on a database that predates it (no-op otherwise)."""
    try:
        BrandSetting.__table__.create(db.engine, checkfirst=True)
    except Exception as e:  # another worker may have created it a moment ago
        print(f"brand_setting: {e}")


def empty():
    return {key: '' for key in FIELDS}


def read_brand():
    """Every field, '' where not set. Raises if the stored brand cannot be read."""
    rows = _read_rows(BrandSetting.__tablename__, db.select(BrandSetting.brand).where(BrandSetting.id == ROW_ID))
    stored = json.loads(rows[0][0]) if rows else {}
    return {key: str(stored.get(key) or '') for key in FIELDS}


def _url_ok(value):
    """https:// or http://, or a path on this site; never another scheme (javascript:, data:) and never markup."""
    starts_ok = value.lower().startswith(('https://', 'http://')) or (value.startswith('/') and not value.startswith('//'))
    return starts_ok and not any(ch in value for ch in ' \t\r\n<>"\'`')


def validate(body):
    """(changes, None) for a valid PUT body, else (None, message). Only the fields given change; '' clears one."""
    if not isinstance(body, dict) or not body:
        return None, 'Send a JSON object with at least one of: ' + ', '.join(FIELDS)
    unknown = sorted(set(body) - set(FIELDS))
    if unknown:
        return None, f"Unknown field{'s' if len(unknown) > 1 else ''}: {', '.join(unknown)}"
    changes = {}
    for key, value in body.items():
        if not isinstance(value, str):
            return None, f'{key} must be text'
        value = value.strip()
        if len(value) > FIELDS[key]:
            return None, f'{key} is longer than {FIELDS[key]} characters'
        if value and key in URL_FIELDS and not _url_ok(value):
            return None, f'{key} must start with https:// (or be a path starting with /) and have no spaces or quotes'
        changes[key] = value
    return changes, None


def save_brand(changes, actor):
    """Apply validated changes and return the whole brand."""
    current = read_brand()
    current.update(changes)
    stored = {key: value for key, value in current.items() if value}
    row = db.session.get(BrandSetting, ROW_ID)
    if row is None:
        row = BrandSetting(id=ROW_ID)
        db.session.add(row)
    row.brand, row.updated_by, row.updated_at = json.dumps(stored), actor, datetime.now(timezone.utc)
    db.session.commit()
    return read_brand()


def clear_brand():
    """Back to unbranded: the site shows its placeholders again."""
    row = db.session.get(BrandSetting, ROW_ID)
    if row is not None:
        db.session.delete(row)
        db.session.commit()
    return empty()
