"""add minecraft account linking

Revision ID: 7c2c2d4a1f90
Revises: 2f0f7c1d9a6b
Create Date: 2026-07-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '7c2c2d4a1f90'
down_revision = '2f0f7c1d9a6b'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('server', schema=None) as batch_op:
        batch_op.add_column(sa.Column('plugin_api_key', sa.String(length=128), nullable=True))
        batch_op.create_unique_constraint('uq_server_plugin_api_key', ['plugin_api_key'])

    with op.batch_alter_table('player_server_access', schema=None) as batch_op:
        batch_op.alter_column('access_code_id', existing_type=sa.Integer(), nullable=True)

    op.create_table(
        'minecraft_link_code',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('server_id', sa.Integer(), nullable=False),
        sa.Column('link_code', sa.String(length=12), nullable=False),
        sa.Column('minecraft_uuid', sa.String(length=36), nullable=False),
        sa.Column('minecraft_name', sa.String(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['server_id'], ['server.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('link_code')
    )
    op.create_index('ix_minecraft_link_code_server_uuid', 'minecraft_link_code', ['server_id', 'minecraft_uuid'])

    op.create_table(
        'minecraft_player_identity',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('server_id', sa.Integer(), nullable=False),
        sa.Column('minecraft_uuid', sa.String(length=36), nullable=False),
        sa.Column('minecraft_name', sa.String(length=32), nullable=False),
        sa.Column('verified_at', sa.DateTime(), nullable=False),
        sa.Column('last_seen_at', sa.DateTime(), nullable=True),
        sa.Column('total_playtime_seconds', sa.Integer(), nullable=False),
        sa.Column('current_session_started_at', sa.DateTime(), nullable=True),
        sa.Column('is_online', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['server_id'], ['server.id']),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('server_id', 'minecraft_uuid', name='unique_server_minecraft_uuid'),
        sa.UniqueConstraint('user_id', 'server_id', name='unique_user_server_minecraft_identity')
    )
    op.create_index('ix_minecraft_player_identity_server_id', 'minecraft_player_identity', ['server_id'])

    op.create_table(
        'minecraft_play_session',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('identity_id', sa.Integer(), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=False),
        sa.Column('ended_at', sa.DateTime(), nullable=True),
        sa.Column('duration_seconds', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['identity_id'], ['minecraft_player_identity.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_minecraft_play_session_identity_id', 'minecraft_play_session', ['identity_id'])


def downgrade():
    op.drop_index('ix_minecraft_play_session_identity_id', table_name='minecraft_play_session')
    op.drop_table('minecraft_play_session')
    op.drop_index('ix_minecraft_player_identity_server_id', table_name='minecraft_player_identity')
    op.drop_table('minecraft_player_identity')
    op.drop_index('ix_minecraft_link_code_server_uuid', table_name='minecraft_link_code')
    op.drop_table('minecraft_link_code')

    with op.batch_alter_table('player_server_access', schema=None) as batch_op:
        batch_op.alter_column('access_code_id', existing_type=sa.Integer(), nullable=False)

    with op.batch_alter_table('server', schema=None) as batch_op:
        batch_op.drop_constraint('uq_server_plugin_api_key', type_='unique')
        batch_op.drop_column('plugin_api_key')
