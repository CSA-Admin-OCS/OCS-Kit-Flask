from __init__ import db


class BusinessSite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    revision = db.Column(db.Integer, nullable=False)
    content = db.Column(db.JSON, nullable=False)


def ensure_table():
    BusinessSite.__table__.create(db.engine, checkfirst=True)
