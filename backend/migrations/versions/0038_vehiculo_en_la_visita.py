"""Vehículo con el que llega una visita y quién conduce un vehículo de residente.

Revision ID: 0038_vehiculo_en_la_visita
Revises: 0037_qr_hecho_por_admin
Create Date: 2026-12-03 03:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '0038_vehiculo_en_la_visita'
down_revision = '0037_qr_hecho_por_admin'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    visit_columns = {column['name'] for column in inspector.get_columns('visits')}
    with op.batch_alter_table('visits') as batch:
        if 'vehicle_plate' not in visit_columns:
            batch.add_column(sa.Column('vehicle_plate', sa.String(length=10), nullable=True))
        if 'vehicle_type' not in visit_columns:
            batch.add_column(sa.Column('vehicle_type', sa.String(length=10), nullable=True))
        if 'vehicle_spot_id' not in visit_columns:
            batch.add_column(sa.Column('vehicle_spot_id', sa.Integer(), nullable=True))
            batch.create_foreign_key(
                'fk_visits_vehicle_spot_id_parking_spots', 'parking_spots', ['vehicle_spot_id'], ['id']
            )
        if 'vehicle_without_spot' not in visit_columns:
            batch.add_column(
                sa.Column('vehicle_without_spot', sa.Boolean(), nullable=False, server_default=sa.false())
            )
    existing_indexes = {index['name'] for index in sa.inspect(op.get_bind()).get_indexes('visits')}
    if 'ix_visits_vehicle_plate' not in existing_indexes:
        op.create_index('ix_visits_vehicle_plate', 'visits', ['vehicle_plate'])

    movement_columns = {column['name'] for column in inspector.get_columns('vehicle_movements')}
    with op.batch_alter_table('vehicle_movements') as batch:
        if 'driver_id' not in movement_columns:
            batch.add_column(sa.Column('driver_id', sa.Integer(), nullable=True))
            batch.create_foreign_key('fk_vehicle_movements_driver_id_users', 'users', ['driver_id'], ['id'])
        if 'driver_name' not in movement_columns:
            batch.add_column(sa.Column('driver_name', sa.String(length=120), nullable=True))


def downgrade():
    inspector = sa.inspect(op.get_bind())
    movement_columns = {column['name'] for column in inspector.get_columns('vehicle_movements')}
    with op.batch_alter_table('vehicle_movements') as batch:
        if 'driver_name' in movement_columns:
            batch.drop_column('driver_name')
        if 'driver_id' in movement_columns:
            batch.drop_constraint('fk_vehicle_movements_driver_id_users', type_='foreignkey')
            batch.drop_column('driver_id')
    existing_indexes = {index['name'] for index in inspector.get_indexes('visits')}
    if 'ix_visits_vehicle_plate' in existing_indexes:
        op.drop_index('ix_visits_vehicle_plate', table_name='visits')
    visit_columns = {column['name'] for column in inspector.get_columns('visits')}
    with op.batch_alter_table('visits') as batch:
        if 'vehicle_without_spot' in visit_columns:
            batch.drop_column('vehicle_without_spot')
        if 'vehicle_spot_id' in visit_columns:
            batch.drop_constraint('fk_visits_vehicle_spot_id_parking_spots', type_='foreignkey')
            batch.drop_column('vehicle_spot_id')
        if 'vehicle_type' in visit_columns:
            batch.drop_column('vehicle_type')
        if 'vehicle_plate' in visit_columns:
            batch.drop_column('vehicle_plate')
