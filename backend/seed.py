"""Cuentas y datos de prueba para una base vacía.

Las contraseñas de las cuentas de prueba nunca se escriben en el código ni se
muestran en la consola (SEC-004 y SEC-013): se leen de variables de entorno, una
por rol. Lo que se agrega después para probar cada opción está en demo_data.py.
"""

import logging
import os
import secrets
import string
from pathlib import Path

from flask import current_app
from werkzeug.security import check_password_hash, generate_password_hash

from auth import close_sessions
from config import is_production
from extensions import db
from models import (
    Announcement,
    Apartment,
    CommonArea,
    PackageItem,
    ParkingSpot,
    ResidentialUnit,
    StorageRoom,
    Tower,
    User,
)
from time_utils import utc_now
from validators import validate_strong_password

logger = logging.getLogger(__name__)

#: Cada cuenta de prueba que crea la semilla y la variable de entorno que guarda su
#: contraseña. Las que se agregan después (demo_data.py) usan las mismas variables.
DEMO_PASSWORD_VARS = {
    "admin@domux.com": "SEED_ADMIN_PASSWORD",
    "guardia@domux.com": "SEED_GUARD_PASSWORD",
    "maria@domux.com": "SEED_RESIDENT_PASSWORD",
    "carlos@domux.com": "SEED_RESIDENT_PASSWORD",
}


def _env_password(var):
    """Devuelve la contraseña de una variable si existe y cumple la política."""
    value = os.environ.get(var, "")
    if value and validate_strong_password(value):
        logger.warning("%s no cumple la política de contraseñas y no se usó.", var)
        return ""
    return value


def _random_password():
    """Crea una contraseña al azar que cumple la política de DOMUX."""
    alphabet = string.ascii_letters + string.digits
    body = "".join(secrets.choice(alphabet) for _ in range(12))
    # El final garantiza mayúscula, minúscula, número y símbolo.
    return f"{body}Aa1*"


#: Contraseñas creadas al azar en este arranque, una por variable (solo en desarrollo). La
#: semilla y los datos de prueba usan la misma: así cada rol tiene una sola contraseña.
_generated_passwords = {}


def demo_password(var):
    """La contraseña de prueba de una variable: la del entorno o, en desarrollo, una al azar.

    En producción devuelve None si la variable falta o no cumple la política.
    """
    password = _env_password(var)
    if password:
        return password
    if is_production():
        return None
    if var not in _generated_passwords:
        _generated_passwords[var] = _random_password()
    return _generated_passwords[var]


def _save_generated_credentials(credentials):
    """Guarda en instance/ las contraseñas creadas al azar en desarrollo.

    La carpeta instance/ está fuera de Git, así que el archivo nunca se sube. Se
    usa en lugar de la consola para que las contraseñas no queden en los registros.
    Si el archivo ya existe, se agregan o se actualizan las cuentas y las demás se
    conservan.
    """
    folder = Path(current_app.instance_path)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "demo_credentials.txt"
    saved = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            email, separator, password = line.partition(": ")
            if separator:
                saved[email.strip()] = password
    saved.update(credentials)
    lines = [f"{email}: {password}" for email, password in saved.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o600)
    logger.warning(
        "Se crearon contraseñas al azar para las cuentas de prueba; están en %s.",
        path,
    )


def remember_generated_credentials(credentials):
    """Anota en instance/demo_credentials.txt las cuentas cuya contraseña se creó al azar.

    Las que salen de una variable del entorno nunca se escriben en un archivo.
    """
    generated = set(_generated_passwords.values())
    chosen = {email: password for email, password in credentials.items() if password in generated}
    if chosen:
        _save_generated_credentials(chosen)


def _demo_passwords():
    """Reúne las contraseñas de las cuentas de prueba, una por variable.

    En producción, si falta alguna variable, devuelve None y no se crean cuentas
    de prueba. En desarrollo crea al azar las que falten.
    """
    variables = set(DEMO_PASSWORD_VARS.values())
    if is_production():
        missing = sorted(var for var in variables if not _env_password(var))
        if missing:
            logger.warning(
                "No se crearon las cuentas de prueba: faltan %s.", ", ".join(missing)
            )
            return None
    passwords = {var: demo_password(var) for var in variables}
    remember_generated_credentials({email: passwords[var] for email, var in DEMO_PASSWORD_VARS.items()})
    return passwords


def sync_demo_passwords():
    """Pone a las cuentas de prueba la contraseña que diga el entorno: la de su rol.

    Para cambiar una contraseña de prueba basta con cambiar su variable y reiniciar
    el servidor; no hace falta borrar la base. Cambia la de todas las cuentas de
    prueba de ese rol, las de la semilla y las de demo_data.py. Solo toca las que
    existan y nunca muestra la contraseña. No toca las cuentas en las que la persona
    o la administración ya cambiaron la contraseña (``password_changed_at``).
    """
    # Se importa aquí y no arriba porque demo_data importa este módulo.
    from demo_data import NEW_ACCOUNT_VARS

    accounts = {**DEMO_PASSWORD_VARS, **NEW_ACCOUNT_VARS}
    changed = False
    # Las cuentas nuevas de un rol comparten el mismo hash: se revisa una sola vez.
    checked = {}
    for var in sorted(set(accounts.values())):
        password = _env_password(var)
        if not password:
            # En el servidor de pruebas se avisa: las cuentas siguen con su clave vieja.
            if is_production() and not os.environ.get(var):
                logger.warning(
                    "%s no está configurada: las cuentas de prueba de ese rol conservan su contraseña anterior.",
                    var,
                )
            continue
        emails = [email for email, account_var in accounts.items() if account_var == var]
        new_hash = None
        for user in User.query.filter(User.email.in_(emails)).order_by(User.email).all():
            if user.password_changed_at is not None:
                # Alguien cambió esta contraseña (o la administración la restableció): se respeta.
                continue
            key = (user.password_hash, var)
            if key not in checked:
                checked[key] = check_password_hash(user.password_hash, password)
            if checked[key]:
                continue
            new_hash = new_hash or generate_password_hash(password)
            user.password_hash = new_hash
            # Quien tenía una sesión abierta con la contraseña anterior ya no entra con ella.
            close_sessions(user)
            changed = True
            logger.info("Contraseña de prueba de %s actualizada desde %s.", user.email, var)
    if changed:
        db.session.commit()


def _create_demo_structure():
    """Crea dos torres con cuatro apartamentos cada una y parqueaderos y un cuarto de ejemplo.

    Devuelve los apartamentos por (torre, código) para vincular a los residentes.
    """
    apartments = {}
    for tower_name in ("Torre 1", "Torre 2"):
        tower = Tower(name=tower_name, floors=10)
        db.session.add(tower)
        for floor in (1, 2):
            for number in (1, 2):
                code = f"{floor}{number:02d}"
                apartments[(tower_name, code)] = Apartment(
                    tower=tower, code=code, floor=floor, number=int(code), unit=ResidentialUnit()
                )
    db.session.add_all(apartments.values())
    db.session.add_all([
        ParkingSpot(code="V-01", kind="visitante", location="Frente a la portería"),
        ParkingSpot(code="V-02", kind="visitante", location="Frente a la portería"),
        ParkingSpot(code="V-03", kind="visitante", location="Junto a la zona BBQ"),
        ParkingSpot(
            code="P-101", kind="residente", location="Sótano 1",
            apartment=apartments[("Torre 1", "101")],
        ),
        StorageRoom(code="C-101", apartment=apartments[("Torre 1", "101")]),
    ])
    return apartments


def seed_if_empty():
    """Crea las cuentas y los datos de prueba si la base no tiene usuarios."""
    if User.query.first() is not None:
        return
    passwords = _demo_passwords()
    if passwords is None:
        return

    apartments = _create_demo_structure()
    admin = User(
        name="Administración",
        last_name="Domux",
        email="admin@domux.com",
        password_hash=generate_password_hash(passwords["SEED_ADMIN_PASSWORD"]),
        role="ADMIN",
        occupancy_type="propietario",
    )
    guardia = User(
        name="Guardia",
        last_name="Principal",
        email="guardia@domux.com",
        password_hash=generate_password_hash(passwords["SEED_GUARD_PASSWORD"]),
        role="GUARD",
        occupancy_type="propietario",
    )
    residente1 = User(
        name="María",
        last_name="Gómez",
        email="maria@domux.com",
        password_hash=generate_password_hash(passwords["SEED_RESIDENT_PASSWORD"]),
        role="RESIDENT",
        apartment_ref=apartments[("Torre 1", "101")],
        phone="3000000001",
        document_id="1000000001",
        occupancy_type="propietario",
    )
    residente2 = User(
        name="Carlos",
        last_name="Pérez",
        email="carlos@domux.com",
        password_hash=generate_password_hash(passwords["SEED_RESIDENT_PASSWORD"]),
        role="RESIDENT",
        apartment_ref=apartments[("Torre 2", "202")],
        phone="3000000002",
        document_id="1000000002",
        occupancy_type="arrendatario",
    )
    db.session.add_all([admin, guardia, residente1, residente2])
    db.session.commit()

    db.session.add_all([
        CommonArea(name="Salón social", capacity=40, allow_full_day=True),
        CommonArea(name="Gimnasio", capacity=15),
        CommonArea(name="Cancha múltiple", capacity=20),
        CommonArea(name="Zona BBQ", capacity=25),
    ])
    db.session.add(Announcement(
        title="¡Bienvenido a Domux!",
        message=(
            "Esta es la app de gestión de la unidad residencial. Aquí verás "
            "los anuncios de administración, tus PQRS, tus reservas y las "
            "notificaciones de paquetes y visitantes."
        ),
        author_id=admin.id,
    ))
    db.session.add_all([
        PackageItem(
            resident_id=residente1.id,
            registered_by=guardia.id,
            description="Paquete de prueba pendiente",
            status="pendiente",
        ),
        PackageItem(
            resident_id=residente2.id,
            registered_by=guardia.id,
            description="Paquete de prueba por llegar",
            status="por_llegar",
        ),
        PackageItem(
            resident_id=residente1.id,
            registered_by=guardia.id,
            description="Paquete de prueba entregado",
            status="entregado",
            delivered_at=utc_now(),
            delivered_to=residente1.full_name,
            delivered_by_id=guardia.id,
        ),
    ])
    db.session.commit()

    logger.info(
        "Datos de prueba creados: administración, portería, dos residentes y la estructura de ejemplo."
    )
