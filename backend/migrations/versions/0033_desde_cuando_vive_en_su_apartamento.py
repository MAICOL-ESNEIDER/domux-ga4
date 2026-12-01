"""Cada residente recuerda desde cuándo vive en su apartamento.

Sirve para que un residente que llega a un apartamento no vea las visitas que se registraron antes de su
llegada. En las cuentas que ya existen queda vacío (sin límite): no se esconde nada de lo que ya veían.

Revision ID: 0033_desde_cuando_vive_en_su_apartamento
Revises: 0032_cuando_cambio_su_clave
Create Date: 2026-12-01 01:10:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '0033_desde_cuando_vive_en_su_apartamento'
down_revision = '0032_cuando_cambio_su_clave'
branch_labels = None
depends_on = None


def _columns():
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns('users')}


def upgrade():
    if 'apartment_since' not in _columns():
        with op.batch_alter_table('users') as batch:
            batch.add_column(sa.Column('apartment_since', sa.DateTime(), nullable=True))


def downgrade():
    if 'apartment_since' in _columns():
        with op.batch_alter_table('users') as batch:
            batch.drop_column('apartment_since')
