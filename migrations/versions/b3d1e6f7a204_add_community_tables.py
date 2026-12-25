"""add community tables

Revision ID: b3d1e6f7a204
Revises: 7c2c2d4a1f90
Create Date: 2026-12-25 02:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'b3d1e6f7a204'
down_revision = '7c2c2d4a1f90'
branch_labels = None
depends_on = None


def upgrade():
    # app.py při startu zakládá chybějící tabulky sám, takže už tu být můžou
    if sa.inspect(op.get_bind()).has_table('player_stat_snapshot'):
        return
    op.create_table(
        'player_stat_snapshot',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('server_id', sa.Integer(), nullable=False),
        sa.Column('minecraft_uuid', sa.String(length=36), nullable=False),
        sa.Column('minecraft_name', sa.String(length=32), nullable=False),
        sa.Column('month', sa.String(length=7), nullable=False),
        sa.Column('taken_at', sa.DateTime(), nullable=False),
        sa.Column('data', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['server_id'], ['server.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('server_id', 'minecraft_uuid', 'month', name='unique_server_player_month'),
    )
    op.create_table(
        'hall_record',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('server_id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=30), nullable=False),
        sa.Column('minecraft_uuid', sa.String(length=36), nullable=False),
        sa.Column('minecraft_name', sa.String(length=32), nullable=False),
        sa.Column('value', sa.BigInteger(), nullable=False),
        sa.Column('previous_name', sa.String(length=32), nullable=True),
        sa.Column('achieved_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['server_id'], ['server.id']),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade():
    op.drop_table('hall_record')
    op.drop_table('player_stat_snapshot')
