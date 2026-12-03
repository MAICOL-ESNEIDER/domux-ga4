"""El paquete guarda quién lo recogió (documento y si fue el propietario) y sus recordatorios al dueño.

En las entregas que ya existen queda vacío: no se inventa nada sobre quién recogió. Los paquetes que
ya esperan en portería empiezan con 0 recordatorios.

Revision ID: 0034_quien_recoge_el_paquete
Revises: 0033_llegada_al_apartamento
Create Date: 2026-12-02 20:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '0034_quien_recoge_el_paquete'
down_revision = '0033_llegada_al_apartamento'
branch_labels = None
depends_on = None


def _columns():
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns('packages')}


def upgrade():
    existing = _columns()
    with op.batch_alter_table('packages') as batch:
        if 'delivered_to_document' not in existing:
            batch.add_column(sa.Column('delivered_to_document', sa.String(length=30), nullable=True))
        if 'delivered_to_owner' not in existing:
            batch.add_column(sa.Column('delivered_to_owner', sa.Boolean(), nullable=True))
        if 'reminders_sent' not in existing:
            batch.add_column(sa.Column('reminders_sent', sa.Integer(), nullable=False, server_default='0'))
        if 'last_reminder_at' not in existing:
            batch.add_column(sa.Column('last_reminder_at', sa.DateTime(), nullable=True))


def downgrade():
    existing = _columns()
    with op.batch_alter_table('packages') as batch:
        for name in ('last_reminder_at', 'reminders_sent', 'delivered_to_owner', 'delivered_to_document'):
            if name in existing:
                batch.drop_column(name)
