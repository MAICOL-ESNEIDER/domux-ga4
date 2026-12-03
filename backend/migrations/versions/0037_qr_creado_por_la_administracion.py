"""El QR de visitas lo puede crear la administración en nombre de un residente.

Revision ID: 0037_qr_creado_por_la_administracion
Revises: 0036_lista_de_espera_y_recordatorios
Create Date: 2026-12-02 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '0037_qr_creado_por_la_administracion'
down_revision = '0036_lista_de_espera_y_recordatorios'
branch_labels = None
depends_on = None


def _columns():
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns('visit_qr_passes')}


def upgrade():
    if 'created_by_admin_id' not in _columns():
        with op.batch_alter_table('visit_qr_passes') as batch:
            batch.add_column(sa.Column('created_by_admin_id', sa.Integer(), nullable=True))
            batch.create_foreign_key(
                'fk_visit_qr_passes_created_by_admin_id_users', 'users', ['created_by_admin_id'], ['id']
            )


def downgrade():
    if 'created_by_admin_id' in _columns():
        with op.batch_alter_table('visit_qr_passes') as batch:
            batch.drop_constraint('fk_visit_qr_passes_created_by_admin_id_users', type_='foreignkey')
            batch.drop_column('created_by_admin_id')
