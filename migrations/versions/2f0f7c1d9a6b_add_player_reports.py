"""add player reports

Revision ID: 2f0f7c1d9a6b
Revises: 5a8e9a480893
Create Date: 2026-06-30 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '2f0f7c1d9a6b'
down_revision = '5a8e9a480893'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'player_report',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('server_id', sa.Integer(), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['author_id'], ['user.id']),
        sa.ForeignKeyConstraint(['server_id'], ['server.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_player_report_server_id', 'player_report', ['server_id'])
    op.create_index('ix_player_report_status', 'player_report', ['status'])


def downgrade():
    op.drop_index('ix_player_report_status', table_name='player_report')
    op.drop_index('ix_player_report_server_id', table_name='player_report')
    op.drop_table('player_report')
