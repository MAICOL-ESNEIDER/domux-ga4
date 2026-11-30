"""Seguridad de la web de administración (HU-074, RN-006 y RNF-005).

- La sesión es una cookie firmada con una clave derivada de JWT_SECRET: el navegador la manda sola,
  pero JavaScript no puede leerla (HttpOnly), en producción solo viaja por HTTPS (Secure) y solo
  hacia las páginas de la web (Path).
- Cada formulario que cambia algo lleva un código contra CSRF; sin él la página responde 400.
- La sesión vence a los 30 minutos sin actividad y, pase lo que pase, a las 8 horas.
- En cada página se vuelve a comprobar en la base que la cuenta existe, está activa y es de la
  administración: desactivar a alguien le cierra la web de inmediato.
- Las páginas salen con cabeceras que impiden meterlas dentro de otro sitio, adivinar tipos de
  archivo, cargar scripts de otro origen y guardarlas en la memoria del navegador.
"""

import hashlib
import hmac
import secrets
import time
from datetime import timedelta
from functools import wraps
from urllib.parse import urlsplit

from flask import abort, flash, g, redirect, request, session, url_for

from auth import JWT_SECRET
from config import is_production
from errors import is_web_path
from extensions import db
from models import User
from services.legal_acceptance import acceptance_pending
from web import bp

#: Segundos sin actividad después de los cuales la sesión se cierra sola.
IDLE_SECONDS = 30 * 60
#: Segundos que vale haber escrito la contraseña otra vez para descargar copias y archivos.
PASSWORD_CONFIRM_SECONDS = 10 * 60
#: Páginas que puede usar quien tiene pendiente poner una contraseña propia.
PASSWORD_CHANGE_PAGES = frozenset({"web.password_change", "web.password_change_submit", "web.logout"})
#: Páginas que puede usar quien aún no aceptó los textos legales: aceptarlos, cambiar la contraseña y salir.
ACCEPTANCE_PAGES = frozenset({"web.legal_accept", "web.legal_accept_submit"}) | PASSWORD_CHANGE_PAGES

#: Horas que dura una sesión como máximo, aunque la persona no deje de usarla.
SESSION_HOURS = 8

#: Qué puede cargar una página: todo sale de este mismo servidor, salvo las imágenes de las
#: PQRS y los comunicados, que se guardan como data URL (RNF-005).
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "img-src 'self' data:",
    "media-src 'self'",
    "style-src 'self'",
    "script-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


def configure(app):
    """Cookie de sesión, clave y cabeceras de seguridad de la web."""
    # Otra clave distinta de la de los tokens, derivada de la misma variable secreta.
    app.secret_key = hmac.new(JWT_SECRET.encode(), b"domux-web-sesion", hashlib.sha256).hexdigest()
    app.config.update(
        SESSION_COOKIE_NAME="domux_web",
        SESSION_COOKIE_PATH="/web",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=is_production(),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=SESSION_HOURS),
    )

    @app.before_request
    def start_web_request():
        # Cada página parte sin datos de la anterior. (En el servidor ya es así; en las pruebas,
        # que comparten un solo contexto, hace falta limpiarlos.)
        if is_web_path(request.path):
            for key in ("web_user", "unread_count", "unit_brand"):
                g.pop(key, None)

    @app.after_request
    def add_security_headers(response):
        if request.path.startswith("/api/") and not is_web_path(request.path):
            # La API también lleva datos de personas: no se guardan en cachés y el navegador no adivina tipos.
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("Cache-Control", "no-store")
            if is_production():
                response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
            return response
        if not is_web_path(request.path):
            return response
        # Una ruta puede traer una política más estricta propia (los adjuntos de las PQRS); esa no se pisa.
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if is_production():
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        # Las páginas llevan datos de residentes: el navegador no debe guardarlas. Los archivos de
        # diseño (CSS, JS) y el logo de la unidad los guarda y los revalida en cada visita (si no
        # cambiaron, el servidor responde 304 sin volver a enviarlos), así un cambio llega al instante.
        if request.endpoint not in ("web.static", "web.unit_logo"):
            response.headers["Cache-Control"] = "no-store"
        return response


# --- Código contra CSRF ---------------------------------------------------------------------------

def csrf_token():
    """El código de este navegador; se crea la primera vez que se pide."""
    token = session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf"] = token
    return token


@bp.before_request
def check_csrf():
    """Todo lo que cambia algo (POST) debe traer el código de la sesión."""
    if request.method == "HEAD" and request.url_rule is not None and "POST" in request.url_rule.methods:
        # Flask le agrega HEAD a toda ruta con GET y algunas vistas, al no ver un GET, seguían a la parte que
        # guarda el formulario: con un HEAD sin código se podían borrar las reglas o los datos de una zona.
        abort(405)
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
    expected = session.get("csrf") or ""
    if not expected or not hmac.compare_digest(sent, expected):
        abort(400, description="csrf")
    return None


# --- Sesión de la administración ------------------------------------------------------------------

def safe_next(target):
    """Una dirección de la web a la que volver después de iniciar sesión, o None.

    Solo se aceptan rutas de la propia web: nunca otro sitio (redirección abierta).
    """
    if not target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or not parts.path.startswith("/web/"):
        return None
    if parts.path.startswith("/web/login") or parts.path.startswith("/web/static"):
        return None
    return parts.path + (f"?{parts.query}" if parts.query else "")


def start_session(user):
    """Abre la sesión de un administrador. Se parte de una sesión limpia (fijación de sesión)."""
    session.clear()
    session.permanent = True
    session["uid"] = user.id
    # La versión de las sesiones de la persona: si sube (le restablecen la contraseña), esta se cierra.
    session["ver"] = user.token_version or 0
    now = int(time.time())
    session["start"] = now   # el límite de 8 horas se cuenta desde aquí, sin importar la actividad
    session["seen"] = now
    session["csrf"] = secrets.token_urlsafe(32)


def end_session():
    session.clear()


def current_admin():
    """El administrador de la sesión, o ``(None, motivo)`` si no hay uno válido.

    Devuelve siempre una pareja ``(usuario, motivo)``. El motivo, cuando hay uno, es el texto que
    se le muestra a la persona.
    """
    user_id = session.get("uid")
    if not user_id:
        return None, None
    now = int(time.time())
    if now - int(session.get("start", 0)) > SESSION_HOURS * 3600:
        end_session()
        return None, f"Tu sesión llegó al límite de {SESSION_HOURS} horas. Inicia sesión de nuevo."
    if now - int(session.get("seen", 0)) > IDLE_SECONDS:
        end_session()
        return None, "Tu sesión se cerró por inactividad. Inicia sesión de nuevo."
    user = db.session.get(User, user_id)
    if user is None or not user.is_active or user.role != "ADMIN":
        end_session()
        return None, "Tu sesión ya no es válida. Inicia sesión de nuevo."
    if int(session.get("ver", 0)) != (user.token_version or 0):
        end_session()
        return None, "Tu sesión se cerró porque cambió tu contraseña. Inicia sesión de nuevo."
    session["seen"] = now
    return user, None


def login_required(view):
    """Deja pasar solo a un administrador con la sesión abierta; los demás van al inicio de sesión."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        user, reason = current_admin()
        if user is None:
            if reason:
                flash(reason, "error")
            target = safe_next(request.full_path.rstrip("?")) if request.method == "GET" else None
            # Al inicio no hace falta recordarlo: es adonde se va de todas formas.
            if target is None or target == url_for("web.panel"):
                return redirect(url_for("web.login"))
            return redirect(url_for("web.login", next=target))
        g.web_user = user
        # Con una contraseña que le puso otro administrador, primero debe poner una propia.
        if user.must_change_password and request.endpoint not in PASSWORD_CHANGE_PAGES:
            return redirect(url_for("web.password_change"))
        # Sin aceptar los textos legales (o con textos nuevos desde la última vez), primero la pantalla «Acepto».
        if request.endpoint not in ACCEPTANCE_PAGES and acceptance_pending(user):
            return redirect(url_for("web.legal_accept"))
        return view(*args, **kwargs)

    return wrapper


def password_confirmed():
    """Dice si el administrador escribió su contraseña hace poco (para descargar copias y archivos)."""
    return int(time.time()) - int(session.get("pwd_at", 0)) <= PASSWORD_CONFIRM_SECONDS


def mark_password_confirmed():
    session["pwd_at"] = int(time.time())


#: Marca de la sesión que dice «guarda este correo en las cuentas recientes de este navegador».
REMEMBER_ACCOUNT_KEY = "recordar_cuenta"


def mark_account_to_remember():
    """Anota que la persona marcó «Recordar mi correo en este equipo» al entrar.

    Va después de ``start_session``, que borra la sesión. El servidor no guarda ninguna lista: solo
    avisa una vez a la página siguiente, y es el navegador el que guarda el correo y el nombre.
    """
    session[REMEMBER_ACCOUNT_KEY] = True


def take_account_to_remember(user):
    """Devuelve el correo y el nombre para guardar en el navegador, una sola vez, o ``None``.

    Nunca incluye la contraseña. Se lee y se borra en la misma página, así que no se repite.
    """
    if user is None or not session.pop(REMEMBER_ACCOUNT_KEY, False):
        return None
    return {"correo": user.email, "nombre": user.full_name}


def password_confirmation_required(back_endpoint):
    """Antes de una descarga delicada pide otra vez la contraseña; va después de ``login_required``.

    Protege si alguien encuentra el computador con la sesión abierta. Al confirmar, la persona
    vuelve a la página ``back_endpoint`` y desde ahí descarga durante unos minutos.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not password_confirmed():
                flash("Por seguridad, escribe tu contraseña para descargar.", "info")
                # Se vuelve a la página con lo que la persona había elegido (tipos, fechas…).
                back = url_for(back_endpoint, **request.args.to_dict(flat=False))
                return redirect(url_for("web.password_confirm", next=back))
            return view(*args, **kwargs)

        return wrapper

    return decorator
