"""Crea la primera cuenta de administración de una base de DOMUX, sin las cuentas de prueba.

Sirve para empezar en la unidad real: se crea la base nueva (con DOMUX_DEMO_DATA=0 y sin las variables
SEED_*), se corre este comando una vez y se entra a la web con esa cuenta.

Uso, desde la carpeta ``backend``::

    python -m scripts.crear_admin --correo admin@mi-conjunto.com --nombre "Ana" --apellido "Pérez"

La contraseña se pide en pantalla (no se muestra al escribirla). En un servidor sin pantalla se puede
dar con la variable DOMUX_ADMIN_CLAVE. No guarda la contraseña en ningún archivo ni la escribe en el registro.
Si ya existe una cuenta con ese correo, no la toca.
"""

import argparse
import getpass
import os
import sys

from werkzeug.security import generate_password_hash

from app import create_app
from extensions import db
from models import AuditLog, User
from time_utils import utc_now
from validators import validate_strong_password


def create_admin(email, name, last_name, password):
    """Crea la cuenta. Devuelve (usuario, None) o (None, el motivo por el que no se creó)."""
    email = (email or "").strip().lower()
    if "@" not in email or "." not in email.split("@")[-1] or len(email) > 120:
        return None, "El correo no es válido."
    if not (name or "").strip():
        return None, "Falta el nombre."
    error = validate_strong_password(password)
    if error:
        return None, error
    if User.query.filter(db.func.lower(User.email) == email).first() is not None:
        return None, "Ya existe una cuenta con ese correo; no se cambió nada."
    user = User(
        name=name.strip(), last_name=(last_name or "").strip(), email=email,
        password_hash=generate_password_hash(password), role="ADMIN", is_active=True,
        password_changed_at=utc_now(),
    )
    db.session.add(user)
    db.session.flush()
    db.session.add(AuditLog(
        entity_type="user", entity_id=user.id, action="first_admin_created", details=None,
        actor_id=user.id, actor_role="ADMIN",
    ))
    db.session.commit()
    return user, None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Crea la primera cuenta de administración.")
    parser.add_argument("--correo", required=True)
    parser.add_argument("--nombre", required=True)
    parser.add_argument("--apellido", default="")
    args = parser.parse_args(argv)
    password = os.environ.get("DOMUX_ADMIN_CLAVE") or getpass.getpass("Contraseña de la cuenta (no se ve al escribir): ")
    if not os.environ.get("DOMUX_ADMIN_CLAVE") and password != getpass.getpass("Escríbela otra vez: "):
        print("Las dos contraseñas no son iguales. No se creó nada.")
        return 1
    app = create_app()
    with app.app_context():
        user, reason = create_admin(args.correo, args.nombre, args.apellido, password)
    if reason:
        print(reason)
        return 1
    print(f"Listo: la cuenta de administración {user.email} quedó creada. Entra a la web con ella.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
