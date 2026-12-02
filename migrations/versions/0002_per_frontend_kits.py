"""per-frontend kits

The kit of each account (users.kit, empty until an admin gives one) and the tables of the Frontends page.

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
    op.create_table('frontend_audit',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('detail', sa.Text(), nullable=False),
    sa.Column('actor', sa.String(length=255), nullable=True),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('frontend_origin',
    sa.Column('origin', sa.String(length=255), nullable=False),
    sa.Column('kit', sa.String(length=32), nullable=False),
    sa.PrimaryKeyConstraint('origin')
    )
    op.create_table('frontend_setting',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('enforcing', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('kit_rule',
    sa.Column('kit', sa.String(length=32), nullable=False),
    sa.Column('request', sa.String(length=255), nullable=False),
    sa.Column('level', sa.String(length=16), nullable=False),
    sa.PrimaryKeyConstraint('kit', 'request')
    )
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kit', sa.String(length=32), nullable=True))


def downgrade():
    raise NotImplementedError('There are no downgrades: restore the backup taken before the upgrade.')
