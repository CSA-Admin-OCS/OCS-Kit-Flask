"""The tables as of the first versioned release.

A database made before versions were recorded already has most of them, so this creates only the ones that are
missing and leaves the rest, with their data, as they are (db_upgrade checks those first, see db_schema.py).

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    def create(name, *columns, index=None):
        if name in existing:
            return
        op.create_table(name, *columns)
        if index:
            op.create_index(f'ix_{name}_{index}', name, [index])

    create('cors_audit',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('action', sa.String(length=16), nullable=False),
    sa.Column('detail', sa.Text(), nullable=False),
    sa.Column('actor', sa.String(length=255), nullable=True),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    create('cors_setting',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('origins', sa.Text(), nullable=False),
    sa.Column('updated_by', sa.String(length=255), nullable=True),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    create('feature_audit',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('feature_id', sa.String(length=64), nullable=False),
    sa.Column('action', sa.String(length=16), nullable=False),
    sa.Column('actor', sa.String(length=255), nullable=True),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    create('feature_override',
    sa.Column('feature_id', sa.String(length=64), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('updated_by', sa.String(length=255), nullable=True),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('feature_id')
    )
    create('feedbacks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('type', sa.String(length=64), nullable=True),
    sa.Column('github_username', sa.String(length=128), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('github_issue_url', sa.String(length=512), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    create('kit_setting',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kit', sa.String(length=64), nullable=False),
    sa.Column('updated_by', sa.String(length=255), nullable=True),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    create('permission_audit',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('request', sa.String(length=255), nullable=False),
    sa.Column('old_level', sa.String(length=16), nullable=True),
    sa.Column('new_level', sa.String(length=16), nullable=True),
    sa.Column('actor', sa.String(length=255), nullable=True),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    create('permission_override',
    sa.Column('request', sa.String(length=255), nullable=False),
    sa.Column('level', sa.String(length=16), nullable=False),
    sa.Column('updated_by', sa.String(length=255), nullable=True),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('request')
    )
    create('personas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_category', sa.String(length=32), nullable=False),
    sa.Column('_alias', sa.String(length=32), nullable=False),
    sa.Column('_bio_map', sa.JSON(), nullable=False),
    sa.Column('_empathy_map', sa.JSON(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('_alias')
    )
    create('role_audit',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('action', sa.String(length=16), nullable=False),
    sa.Column('detail', sa.Text(), nullable=False),
    sa.Column('actor', sa.String(length=255), nullable=True),
    sa.Column('at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    create('role_setting',
    sa.Column('name', sa.String(length=20), nullable=False),
    sa.Column('label', sa.String(length=64), nullable=True),
    sa.Column('tier', sa.Integer(), nullable=False),
    sa.Column('custom', sa.Boolean(), nullable=False),
    sa.Column('updated_by', sa.String(length=255), nullable=True),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('name')
    )
    create('sections',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_name', sa.String(length=255), nullable=False),
    sa.Column('_abbreviation', sa.String(length=255), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('_abbreviation')
    )
    create('topics',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_page_key', sa.String(length=100), nullable=False),
    sa.Column('_page_path', sa.String(length=500), nullable=False),
    sa.Column('_page_title', sa.String(length=200), nullable=False),
    sa.Column('_page_description', sa.Text(), nullable=True),
    sa.Column('_display_name', sa.String(length=100), nullable=True),
    sa.Column('_color', sa.String(length=7), nullable=True),
    sa.Column('_icon', sa.String(length=50), nullable=True),
    sa.Column('_allow_anonymous', sa.Boolean(), nullable=True),
    sa.Column('_moderated', sa.Boolean(), nullable=True),
    sa.Column('_max_posts_per_user', sa.Integer(), nullable=True),
    sa.Column('_created_at', sa.DateTime(), nullable=True),
    sa.Column('_updated_at', sa.DateTime(), nullable=True),
    sa.Column('_is_active', sa.Boolean(), nullable=True),
    sa.Column('_settings', sa.JSON(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('_page_key')
    )
    create('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_name', sa.String(length=255), nullable=False),
    sa.Column('_uid', sa.String(length=255), nullable=False),
    sa.Column('_email', sa.String(length=255), nullable=False),
    sa.Column('_sid', sa.String(length=255), nullable=True),
    sa.Column('_password', sa.String(length=255), nullable=False),
    sa.Column('_role', sa.String(length=20), nullable=False),
    sa.Column('_pfp', sa.String(length=255), nullable=True),
    sa.Column('_grade_data', sa.JSON(), nullable=True),
    sa.Column('_ap_exam', sa.JSON(), nullable=True),
    sa.Column('_class', sa.JSON(), nullable=True),
    sa.Column('_school', sa.String(length=255), nullable=True),
    sa.Column('_game_profile', sa.JSON(), nullable=True),
    sa.Column('token_version', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('_uid')
    )
    create('classrooms',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_name', sa.String(length=255), nullable=False),
    sa.Column('_school_name', sa.String(length=255), nullable=False),
    sa.Column('_owner_teacher_id', sa.Integer(), nullable=False),
    sa.Column('_status', sa.String(length=50), nullable=True),
    sa.Column('_created_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['_owner_teacher_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    create('elementary_leaderboard_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_user_id', sa.Integer(), nullable=True),
    sa.Column('_payload', sa.JSON(), nullable=False),
    sa.Column('_timestamp', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    index='_timestamp')
    create('leaderboard',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_user_id', sa.Integer(), nullable=True),
    sa.Column('_payload', sa.JSON(), nullable=False),
    sa.Column('_timestamp', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    index='_timestamp')
    create('microblogs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_user_id', sa.Integer(), nullable=False),
    sa.Column('_topic_id', sa.Integer(), nullable=True),
    sa.Column('_content', sa.String(length=280), nullable=False),
    sa.Column('_data', sa.JSON(), nullable=True),
    sa.Column('_timestamp', sa.DateTime(), nullable=False),
    sa.Column('_updated_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['_topic_id'], ['topics.id'], ),
    sa.ForeignKeyConstraint(['_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    create('posts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('_user_id', sa.Integer(), nullable=False),
    sa.Column('_parent_id', sa.Integer(), nullable=True),
    sa.Column('_content', sa.Text(), nullable=False),
    sa.Column('_grade_received', sa.String(length=50), nullable=True),
    sa.Column('_page_url', sa.String(length=500), nullable=True),
    sa.Column('_page_title', sa.String(length=200), nullable=True),
    sa.Column('_timestamp', sa.DateTime(), nullable=False),
    sa.Column('_updated_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['_parent_id'], ['posts.id'], ),
    sa.ForeignKeyConstraint(['_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    create('skill_snapshots',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('project_name', sa.String(length=64), nullable=False),
    sa.Column('snapshot_date', sa.DateTime(), nullable=True),
    sa.Column('coding_ability', sa.Integer(), nullable=False),
    sa.Column('collaboration', sa.Integer(), nullable=False),
    sa.Column('problem_solving', sa.Integer(), nullable=False),
    sa.Column('initiative', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    create('study',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('topic', sa.String(length=255), nullable=False),
    sa.Column('subtopic', sa.String(length=255), nullable=False),
    sa.Column('studied', sa.Boolean(), nullable=True),
    sa.Column('timestamp', sa.String(length=50), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    create('user_personas',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('persona_id', sa.Integer(), nullable=False),
    sa.Column('weight', sa.Integer(), nullable=False),
    sa.Column('selected_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['persona_id'], ['personas.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('user_id', 'persona_id')
    )
    create('user_sections',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('section_id', sa.Integer(), nullable=False),
    sa.Column('year', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['section_id'], ['sections.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('user_id', 'section_id')
    )
    create('classroom_student',
    sa.Column('classroom_id', sa.Integer(), nullable=False),
    sa.Column('student_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['classroom_id'], ['classrooms.id'], ),
    sa.ForeignKeyConstraint(['student_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('classroom_id', 'student_id')
    )


def downgrade():
    raise NotImplementedError('There are no downgrades: restore the backup taken before the upgrade.')
