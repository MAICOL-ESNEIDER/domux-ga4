"""Lista de espera de las zonas comunes y recordatorios de las reservas.

Revision ID: 0036_lista_de_espera_y_recordatorios
Revises: 0035_nombre_y_archivo_del_qr
Create Date: 2026-12-02 15:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '0036_lista_de_espera_y_recordatorios'
down_revision = '0035_nombre_y_archivo_del_qr'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {column['name'] for column in inspector.get_columns('reservations')}
    with op.batch_alter_table('reservations') as batch:
        if 'reminder_day_sent_at' not in columns:
            batch.add_column(sa.Column('reminder_day_sent_at', sa.DateTime(), nullable=True))
        if 'reminder_hours_sent_at' not in columns:
            batch.add_column(sa.Column('reminder_hours_sent_at', sa.DateTime(), nullable=True))
    if 'reservation_waitlist' not in inspector.get_table_names():
        op.create_table(
            'reservation_waitlist',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('resident_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('common_area_id', sa.Integer(), sa.ForeignKey('common_areas.id'), nullable=False),
            sa.Column('date', sa.String(length=20), nullable=False),
            sa.Column('time_slot', sa.String(length=40), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
        )
        op.create_index('ix_reservation_waitlist_resident_id', 'reservation_waitlist', ['resident_id'])


def downgrade():
    inspector = sa.inspect(op.get_bind())
    if 'reservation_waitlist' in inspector.get_table_names():
        op.drop_index('ix_reservation_waitlist_resident_id', table_name='reservation_waitlist')
        op.drop_table('reservation_waitlist')
    columns = {column['name'] for column in inspector.get_columns('reservations')}
    with op.batch_alter_table('reservations') as batch:
        if 'reminder_hours_sent_at' in columns:
            batch.drop_column('reminder_hours_sent_at')
        if 'reminder_day_sent_at' in columns:
            batch.drop_column('reminder_day_sent_at')
