"""A person's resume for the Resume builder feature: one per user, readable by everyone signed in.

The lists (skills, experience, education, links) are stored as JSON. api/resume_api.py checks every field
and its length before anything is saved, so what is stored is always plain text of a known size.
"""
from __init__ import db
from model.clock import utc_now


class Resume(db.Model):
    __tablename__ = 'resumes'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True)
    headline = db.Column(db.String(120), nullable=False, default='')
    summary = db.Column(db.Text, nullable=False, default='')
    location = db.Column(db.String(80), nullable=False, default='')
    skills = db.Column(db.JSON, nullable=False, default=list)
    experience = db.Column(db.JSON, nullable=False, default=list)
    education = db.Column(db.JSON, nullable=False, default=list)
    links = db.Column(db.JSON, nullable=False, default=list)
    updated_at = db.Column(db.DateTime, nullable=False, default=utc_now, onupdate=utc_now)

    user = db.relationship('User', backref=db.backref('resume', uselist=False, cascade='all, delete-orphan'))

    def read(self):
        return {
            'uid': self.user.uid,
            'name': self.user.name,
            'headline': self.headline,
            'summary': self.summary,
            'location': self.location,
            'skills': self.skills or [],
            'experience': self.experience or [],
            'education': self.education or [],
            'links': self.links or [],
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


def empty_resume(user):
    """What a person who has not written a resume yet sees: the same shape, nothing filled in."""
    return {'uid': user.uid, 'name': user.name, 'headline': '', 'summary': '', 'location': '',
            'skills': [], 'experience': [], 'education': [], 'links': [], 'updated_at': None}
