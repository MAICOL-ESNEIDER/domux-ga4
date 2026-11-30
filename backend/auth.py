# auth.py — todo lo relacionado con el token: generarlo, leerlo del encabezado
# Authorization, y dos decoradores para proteger las rutas:
#   @token_required            -> exige un token válido (401 si falta o es inválido)
#   @role_required("ADMIN")    -> exige además un rol concreto (403 si no cumple)
# Esta es la "segunda capa de seguridad" de la que habla la GA3: aunque la app
# oculte botones, el backend vuelve a comprobar todo.

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from dotenv import load_dotenv
from flask import request, g

from config import MIN_JWT_SECRET_LENGTH, is_production
from errors import error_response
from extensions import db
from models import DevicePushToken, User
from services.legal_acceptance import ACCEPTANCE_ENDPOINTS, ACCEPTANCE_MESSAGE, acceptance_pending

load_dotenv()

logger = logging.getLogger(__name__)


def load_jwt_secret() -> str:
    """Devuelve la clave que firma los tokens de sesión.

    En producción es obligatoria: sin ella el servidor no arranca, porque con una
    clave conocida cualquiera podría fabricar tokens válidos (SEC-003). En
    desarrollo, si falta, se crea una al azar que dura mientras el servidor esté
    encendido; al reiniciarlo hay que volver a iniciar sesión.
    """
    secret = os.environ.get("JWT_SECRET", "")
    if not secret:
        if is_production():
            raise RuntimeError(
                "Falta la variable JWT_SECRET: el servidor no arranca sin ella."
            )
        logger.warning(
            "JWT_SECRET no está definida: se usa una clave temporal de desarrollo."
        )
        return secrets.token_hex(32)
    if len(secret) < MIN_JWT_SECRET_LENGTH:
        logger.warning(
            "JWT_SECRET tiene menos de %s caracteres: cámbiala por una más larga.",
            MIN_JWT_SECRET_LENGTH,
        )
    return secret


JWT_SECRET = load_jwt_secret()

JWT_ALGORITHM = "HS256"
JWT_EXP_HOURS = 24 * 7  # el token dura 7 días

#: Lo único que puede usar quien tiene pendiente poner una contraseña propia.
PASSWORD_CHANGE_ENDPOINTS = frozenset({"auth.current_session", "auth.change_own_password"})
PASSWORD_CHANGE_MESSAGE = "Antes de continuar debes cambiar tu contraseña."


def generate_token(user: User) -> str:
    payload = {
        "user_id": user.id,
        "role": user.role,
        # La versión de las sesiones de la persona: si sube, este token deja de servir.
        "ver": user.token_version or 0,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXP_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _extraer_token():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    return header.split(" ", 1)[1].strip()


def token_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        token = _extraer_token()
        if not token:
            return error_response(401, "Falta el token de autenticación")
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        except jwt.ExpiredSignatureError:
            return error_response(401, "Tu sesión venció, inicia sesión de nuevo")
        except jwt.PyJWTError:
            return error_response(401, "Token inválido")

        user = db.session.get(User, payload.get("user_id"))
        if user is None:
            return error_response(401, "El usuario del token ya no existe")
        if not getattr(user, "is_active", True):
            return error_response(401, "Tu cuenta se encuentra inhabilitada")
        # Un token de antes de entregar el turno o de cambiar la contraseña ya no sirve. Los tokens
        # anteriores a esta regla no traen versión y valen como la 0.
        if payload.get("ver", 0) != (user.token_version or 0):
            return error_response(401, "Tu sesión se cerró, inicia sesión de nuevo")
        # Con una contraseña que le puso el administrador solo puede entrar a cambiarla.
        if user.must_change_password and request.endpoint not in PASSWORD_CHANGE_ENDPOINTS:
            return error_response(403, PASSWORD_CHANGE_MESSAGE, passwordChangeRequired=True)
        # Con los textos legales sin aceptar (o cambiados desde la última vez) solo puede leerlos y aceptar.
        if request.endpoint not in ACCEPTANCE_ENDPOINTS and acceptance_pending(user):
            return error_response(403, ACCEPTANCE_MESSAGE, legalAcceptanceRequired=True)

        g.current_user = user
        return f(*args, **kwargs)

    return wrapper


def role_required(*roles_permitidos):
    """Deja pasar solo a los roles que la ruta nombra (ADR-015, mínimo privilegio).

    La administración ya no pasa por todas las rutas: cada ruta dice
    explícitamente qué roles la usan, y cualquier otro recibe 403.
    """
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = getattr(g, "current_user", None)
            if user is None:
                return error_response(401, "Autenticación requerida")
            if user.role not in roles_permitidos:
                return error_response(403, "No tienes permiso para hacer esta acción")
            return f(*args, **kwargs)

        return wrapper

    return decorator


def close_sessions(user: User) -> None:
    """Deja sin efecto los tokens que la persona tiene abiertos; queda guardado con el próximo commit.

    También borra sus tokens de avisos al celular: un celular perdido, ya sin sesión, no puede pedir que lo
    quiten y seguiría recibiendo los avisos con su contenido. La app del celular que sigue en uso se
    vuelve a registrar sola al entrar.
    """
    user.token_version = (user.token_version or 0) + 1
    if user.id is not None:
        DevicePushToken.query.filter_by(user_id=user.id).delete(synchronize_session=False)
