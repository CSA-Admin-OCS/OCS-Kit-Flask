"""What admins saved for per-frontend kits (frontend_kits.py explains the whole picture).

Four tables: whether the rules are on, which kit each frontend address gets, the levels a kit raises or closes, and
the log of who changed what. The kit of an account is a column of users. These tables are made by the migrations only
(scripts/db_upgrade.py), never on import.
"""
from datetime import datetime, timezone

from __init__ import db
from model.feature_override import _read_rows

ROW_ID = 1  # frontend_setting holds at most this one row


class FrontendSetting(db.Model):
    __tablename__ = 'frontend_setting'

    id = db.Column(db.Integer, primary_key=True)
    enforcing = db.Column(db.Boolean, nullable=False, default=False)


class FrontendOrigin(db.Model):
    __tablename__ = 'frontend_origin'

    origin = db.Column(db.String(255), primary_key=True)  # as cors.normalize_origin writes it
    kit = db.Column(db.String(32), nullable=False)


class KitRule(db.Model):
    """For callers limited by `kit`, `request` needs at least `level`, or is closed to them."""
    __tablename__ = 'kit_rule'

    kit = db.Column(db.String(32), primary_key=True)
    request = db.Column(db.String(255), primary_key=True)  # "METHOD /route", as in permissions.json
    level = db.Column(db.String(16), nullable=False)


class FrontendAudit(db.Model):
    __tablename__ = 'frontend_audit'

    id = db.Column(db.Integer, primary_key=True)
    detail = db.Column(db.Text, nullable=False, default='')
    actor = db.Column(db.String(255), nullable=True)
    at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    def read(self):
        return {'detail': self.detail, 'by': self.actor, 'at': self.at.isoformat() if self.at else None}


def read_enforcing():
    """Whether the rules are on. False when nothing is saved or the table is not there yet; raises if unreadable."""
    rows = _read_rows(FrontendSetting.__tablename__,
                      db.select(FrontendSetting.enforcing).where(FrontendSetting.id == ROW_ID))
    return bool(rows and rows[0][0])


def read_origins():
    return {origin: kit for origin, kit in _read_rows(FrontendOrigin.__tablename__,
                                                       db.select(FrontendOrigin.origin, FrontendOrigin.kit))}


def read_rules():
    """{(kit, request): level}"""
    return {(kit, line): level for kit, line, level in
            _read_rows(KitRule.__tablename__, db.select(KitRule.kit, KitRule.request, KitRule.level))}


def recent_changes(limit=20):
    return [a.read() for a in FrontendAudit.query.order_by(FrontendAudit.id.desc()).limit(limit)]


def log(detail, actor):
    db.session.add(FrontendAudit(detail=detail, actor=actor))


def save_enforcing(on):
    row = db.session.get(FrontendSetting, ROW_ID)
    if row is None:
        row = FrontendSetting(id=ROW_ID)
        db.session.add(row)
    row.enforcing = on


def save_origin(origin, kit):
    """Give an address a kit, or with kit None forget it."""
    row = db.session.get(FrontendOrigin, origin)
    if kit is None:
        if row:
            db.session.delete(row)
    elif row:
        row.kit = kit
    else:
        db.session.add(FrontendOrigin(origin=origin, kit=kit))


def save_rule(kit, line, level):
    row = db.session.get(KitRule, (kit, line))
    if level is None:
        if row:
            db.session.delete(row)
    elif row:
        row.level = level
    else:
        db.session.add(KitRule(kit=kit, request=line, level=level))
