"""El residente puede ponerle nombre a sus QR y archivar los que ya no sirven.

Revision ID: 0035_nombre_y_archivo_del_qr
Revises: 0034_quien_recoge_el_paquete
Create Date: 2026-12-02 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '0035_nombre_y_archivo_del_qr'
down_revision = '0034_quien_recoge_el_paquete'
branch_labels = None
depends_on = None


def _columns():
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns('visit_qr_passes')}


def upgrade():
    columns = _columns()
    with op.batch_alter_table('visit_qr_passes') as batch:
        if 'label' not in columns:
            batch.add_column(sa.Column('label', sa.String(length=60), nullable=True))
        if 'archived' not in columns:
            batch.add_column(sa.Column('archived', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    columns = _columns()
    with op.batch_alter_table('visit_qr_passes') as batch:
        if 'archived' in columns:
            batch.drop_column('archived')
        if 'label' in columns:
            batch.drop_column('label')
