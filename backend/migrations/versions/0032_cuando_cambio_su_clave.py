"""Cada cuenta recuerda cuándo se cambió su contraseña.

Así el arranque del servidor ya no vuelve a poner la contraseña compartida de las cuentas de prueba en las
que alguien la cambió (o la administración la restableció): ese cambio se respeta.

Revision ID: 0032_cuando_cambio_su_clave
Revises: 0031_visita_con_su_apartamento
Create Date: 2026-11-29 23:20:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '0032_cuando_cambio_su_clave'
down_revision = '0031_visita_con_su_apartamento'
branch_labels = None
depends_on = None


def _columns():
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns('users')}


def upgrade():
    if 'password_changed_at' not in _columns():
        with op.batch_alter_table('users') as batch:
            batch.add_column(sa.Column('password_changed_at', sa.DateTime(), nullable=True))


def downgrade():
    if 'password_changed_at' in _columns():
        with op.batch_alter_table('users') as batch:
            batch.drop_column('password_changed_at')
