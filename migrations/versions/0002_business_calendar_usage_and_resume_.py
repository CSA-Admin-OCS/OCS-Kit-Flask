"""Business calendar, usage and resume tables, and the site brand

The app also creates these four tables when it starts (main.py), so a database that ran a release with them before
this migration existed already has some or all of them. Like 0001, this creates only the ones that are missing.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if 'brand_setting' not in existing:
        op.create_table('brand_setting',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('brand', sa.Text(), nullable=False),
        sa.Column('updated_by', sa.String(length=255), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
        )

    if 'calendar_events' not in existing:
        op.create_table('calendar_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=120), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('location', sa.String(length=120), nullable=False),
        sa.Column('start', sa.DateTime(), nullable=False),
        sa.Column('end', sa.DateTime(), nullable=True),
        sa.Column('all_day', sa.Boolean(), nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
        )
        with op.batch_alter_table('calendar_events', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_calendar_events_start'), ['start'], unique=False)

    if 'resumes' not in existing:
        op.create_table('resumes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('headline', sa.String(length=120), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('location', sa.String(length=80), nullable=False),
        sa.Column('skills', sa.JSON(), nullable=False),
        sa.Column('experience', sa.JSON(), nullable=False),
        sa.Column('education', sa.JSON(), nullable=False),
        sa.Column('links', sa.JSON(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id')
        )

    if 'usage_events' not in existing:
        op.create_table('usage_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('path', sa.String(length=200), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
        )
        with op.batch_alter_table('usage_events', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_usage_events_created_at'), ['created_at'], unique=False)
            batch_op.create_index(batch_op.f('ix_usage_events_path'), ['path'], unique=False)
            batch_op.create_index(batch_op.f('ix_usage_events_user_id'), ['user_id'], unique=False)


def downgrade():
    raise NotImplementedError('There are no downgrades: restore the backup taken before the upgrade.')
