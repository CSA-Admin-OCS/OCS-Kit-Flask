"""vanilla is now website

The kit called vanilla is now called website. Every stored kit name is renamed: the kit an admin applied, the
websites and accounts given a kit, and the per-kit rules. The data is otherwise untouched. A table this database does
not have yet is skipped.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

OLD, NEW = 'vanilla', 'website'
STORED = [('kit_setting', 'kit'), ('frontend_origin', 'kit'), ('kit_rule', 'kit'), ('users', 'kit')]


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table, column in STORED:
        if table in existing:
            op.execute(sa.text(f'UPDATE {table} SET {column} = :new WHERE {column} = :old').bindparams(old=OLD, new=NEW))


def downgrade():
    raise NotImplementedError('There are no downgrades: restore the backup taken before the upgrade.')
