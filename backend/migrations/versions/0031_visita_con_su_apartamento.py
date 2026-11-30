"""Cada visita guarda el apartamento al que iba cuando se registró.

Antes el historial de un hogar se armaba con el apartamento actual de quien autorizó la visita:
si ese residente se mudaba, sus visitas viejas (con documento y foto del visitante) las empezaba a ver
el hogar nuevo. Ahora la visita lleva su propio apartamento y no cambia. Las visitas que ya existían se
llenan con el apartamento actual del residente (las de personas ya mudadas no se pueden corregir solas).

Revision ID: 0031_visita_con_su_apartamento
Revises: 0030_paquetes_en_porteria
Create Date: 2026-11-29 23:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '0031_visita_con_su_apartamento'
down_revision = '0030_paquetes_en_porteria'
branch_labels = None
depends_on = None


def _columns():
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns('visits')}


def upgrade():
    if 'apartment_id' not in _columns():
        with op.batch_alter_table('visits') as batch:
            batch.add_column(sa.Column('apartment_id', sa.Integer(), nullable=True))
            batch.create_foreign_key('fk_visits_apartment_id_apartments', 'apartments', ['apartment_id'], ['id'])
            batch.create_index('ix_visits_apartment_id', ['apartment_id'])
    op.execute(sa.text(
        "UPDATE visits SET apartment_id = (SELECT users.apartment_id FROM users WHERE users.id = visits.resident_id) "
        "WHERE apartment_id IS NULL AND for_unit = :no"
    ).bindparams(no=False))


def downgrade():
    if 'apartment_id' in _columns():
        with op.batch_alter_table('visits') as batch:
            batch.drop_index('ix_visits_apartment_id')
            batch.drop_constraint('fk_visits_apartment_id_apartments', type_='foreignkey')
            batch.drop_column('apartment_id')
