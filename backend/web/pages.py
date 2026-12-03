"""Piezas comunes de las páginas de la web: el menú, lo que ven todas las plantillas y los errores.

Aquí no hay reglas del conjunto: solo lo que se repite en cada página (la barra lateral, los íconos,
el código contra CSRF de los formularios y las páginas de error con el mismo diseño).
"""

from flask import current_app, g, render_template, request, url_for
from markupsafe import Markup

from extensions import db
from models import Notification
from services import unit_service
from services.unit_rules import current_rules
from web import bp, texts
from web.security import csrf_token, current_admin, take_account_to_remember
from web.support import filter_chips
from web.uploads import DOCUMENT_ACCEPT, DOCUMENT_FORMATS_TEXT, MAX_MEDIA_BYTES

#: El menú de la barra lateral. Es el mismo de la app, agrupado como lo aprobó el equipo (DEC-097):
#: cada página es (nombre, ruta, ícono, prefijo de sus rutas). Una página que todavía no existe
#: no se muestra.
MENU = (
    (None, (
        ("Inicio", "web.panel", "home", "web.panel"),
    )),
    ("Operación diaria", (
        ("PQRS", "web.pqrs_list", "chat", "web.pqrs"),
        ("Reservas", "web.reservations_list", "calendar", "web.reservation"),
        ("Comunicados", "web.announcements_list", "megaphone", "web.announcement"),
        ("Paquetería y visitas", "web.registry_packages", "package", "web.registry"),
        ("Notificaciones", "web.notifications_list", "bell", "web.notification"),
        ("Informes", "web.reports_page", "file", "web.report"),
        ("Ayudar a un residente", "web.assist_page", "users", "web.assist"),
    )),
    ("Comunidad", (
        ("Usuarios", "web.users_list", "users", "web.user"),
        ("Estructura de la unidad", "web.structure_towers", "building", "web.structure"),
        ("Documentos de la unidad", "web.documents_list", "file", "web.document"),
    )),
    ("Configuración", (
        ("Datos de la unidad", "web.unit_data", "card", "web.unit"),
        ("Zonas comunes y reglas", "web.zones_list", "sliders", "web.zone"),
        ("Reglas de la unidad", "web.rules_page", "settings", "web.rules"),
        # Un solo lugar para sacar información: descargas a la medida, archivo histórico y respaldos.
        ("Descargas", "web.downloads_page", "archive", ("web.downloads", "web.archive", "web.backup")),
    )),
)

#: Íconos de trazo (viewBox 24). Son texto fijo del programa, nunca datos de nadie.
ICONS = {
    "home": '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
    "chat": '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "megaphone": '<path d="M3 11v3a1 1 0 0 0 1 1h2l5 4V6L6 10H4a1 1 0 0 0-1 1z"/>'
                 '<path d="M15 9a4 4 0 0 1 0 6M18 6a8 8 0 0 1 0 12"/>',
    "package": '<path d="M21 8l-9-5-9 5v8l9 5 9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
    "bell": '<path d="M18 16V11a6 6 0 1 0-12 0v5l-2 2h16z"/><path d="M10 21a2 2 0 0 0 4 0"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/>'
             '<path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5a6.5 6.5 0 0 1 3.5 5.5"/>',
    "building": '<rect x="4" y="3" width="16" height="18" rx="1"/>'
                '<path d="M9 7h2M13 7h2M9 11h2M13 11h2M9 15h2M13 15h2"/>',
    "card": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="11" r="2"/>'
            '<path d="M6 16a3 3 0 0 1 6 0M14 10h4M14 14h4"/>',
    "sliders": '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
    "archive": '<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8"/>'
               '<path d="M10 12h4"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M18.4 5.6l-1.8 1.8M7.4 16.6l-1.8 1.8"/>',
    "filter": '<path d="M4 7h16M7 12h10M10 17h4"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    # Los mismos tres íconos de estado de la app: acierto, en curso y alerta (HU-086).
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "warning": '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
    "file": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "clip": '<path d="M20 11.5l-8 8a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7L9.7 17.2a1.7 1.7 0 0 1-2.4-2.4l7.4-7.4"/>',
    "logout": '<path d="M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4M16 8l4 4-4 4M20 12H9"/>',
    # Íconos de la página de presentación y de la de descarga.
    "download": '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
    "login": '<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 8l4 4-4 4M14 12H4"/>',
    "shield": '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
    "qr": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>'
          '<rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v1M17 20h4M20 17v1"/>',
    "car": '<path d="M5 16h14M3 13l2-6a2 2 0 0 1 2-1h10a2 2 0 0 1 2 1l2 6v5H3z"/><circle cx="7.5" cy="16" r="1.4"/><circle cx="16.5" cy="16" r="1.4"/>',
    "phone": '<rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
    "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    "eye": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>',
    "eye-off": '<path d="M3 3l18 18M10.6 5.1A9.7 9.7 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6A16.6 16.6 0 0 0 2 12s3.5 7 10 7a9.6 9.6 0 0 0 4.4-1.1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
    "chevron": '<path d="M6 9l6 6 6-6"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "bolt": '<path d="M13 3L5 13h6l-1 8 8-10h-6z"/>',
}

ROLE_LABELS = {"ADMIN": "Administración", "GUARD": "Portería", "RESIDENT": "Residente"}

#: Lo que se puede crear desde el botón «+ Nuevo» de la barra de arriba: (texto, página, ícono).
#: Una página que todavía no existe no se muestra.
NEW_ITEMS = (
    ("Comunicado", "web.announcement_new", "megaphone"),
    ("Usuario", "web.user_new", "users"),
    ("Torre", "web.tower_new", "building"),
    ("Apartamento", "web.apartment_new", "building"),
    ("PQRS a nombre de un residente", "web.pqrs_new", "chat"),
)


def package_alert_hours(alert):
    """Las horas sin reclamar que fijó la unidad para esa alerta de paquete («naranja» o «rojo»), o None."""
    rules = current_rules()
    return {"naranja": rules.package_orange_hours, "rojo": rules.package_red_hours}.get(alert)


def icon(name):
    """El ícono como imagen vectorial; para lectores de pantalla no dice nada (el texto va al lado)."""
    return Markup(
        '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        f"{ICONS.get(name, '')}</svg>"
    )


#: El ícono que acompaña a cada tono de un aviso o de una insignia, como en la app: el color nunca
#: es lo único que informa (HU-086). El tono neutro no lleva ícono.
TONE_ICONS = {"success": "check", "progress": "clock", "alert": "warning", "error": "warning", "info": "info"}


def tone_icon(tone):
    """El ícono de un tono («success», «progress», «alert», «error» o «info»); vacío si no tiene."""
    name = TONE_ICONS.get(tone)
    return icon(name) if name else ""


def filters_open():
    """True si la página se pidió con el panel de filtros abierto (botón «Filtros» sin JavaScript)."""
    return request.args.get("filtros") == "1"


def upload_help():
    """Lo que acepta un campo de adjunto de la web: tipos, formatos en palabras y peso máximo en MB."""
    return {
        "accept": DOCUMENT_ACCEPT,
        "formats": DOCUMENT_FORMATS_TEXT,
        "mb": MAX_MEDIA_BYTES // (1024 * 1024),
    }


def csrf_input():
    """El campo escondido con el código contra CSRF que lleva cada formulario que cambia algo."""
    return Markup('<input type="hidden" name="csrf_token" value="{}">').format(csrf_token())


def page_exists(endpoint):
    """Dice si la web ya tiene esa página (para no mostrar enlaces a lo que todavía no existe)."""
    return endpoint in current_app.view_functions


def page_url(page):
    """La dirección de esta misma página en otra página de la lista, conservando los filtros."""
    values = {**(request.view_args or {}), **request.args.to_dict(), "page": page}
    return url_for(request.endpoint, **values)


def unread_notifications():
    """Cuántas notificaciones sin leer tiene el administrador de la sesión (se consulta una vez por página)."""
    user = g.get("web_user")
    if user is None:
        return 0
    if "unread_count" not in g:
        g.unread_count = Notification.query.filter_by(user_id=user.id, is_read=False).count()
    return g.unread_count


def new_items():
    """Las opciones del menú «+ Nuevo» que ya tienen página, con su dirección."""
    return [
        {"label": label, "url": url_for(endpoint), "icon": icon_name}
        for label, endpoint, icon_name in NEW_ITEMS
        if page_exists(endpoint)
    ]


def initials(name):
    """Las iniciales para el círculo de quien entró: «Lucía Vargas» → «LV»; con una sola palabra, sus dos primeras letras."""
    words = (name or "").split()
    letters = words[0][0] + words[1][0] if len(words) > 1 else (words[0][:2] if words else "?")
    return letters.upper()


def unit_brand():
    """El nombre y el logo de la unidad para el encabezado (HU-077); sin datos guardados, vienen vacíos.

    Se consulta una sola vez por página. Si la administración no los ha guardado, la página usa el
    nombre y el logo de DOMUX.
    """
    if "unit_brand" not in g:
        profile = unit_service.get_profile()
        g.unit_brand = {
            "name": profile.name if profile is not None else None,
            "logo_url": (
                url_for("web.unit_logo", v=profile.logo_version)
                if profile is not None and profile.has_logo else None
            ),
        }
    return g.unit_brand


def menu_groups():
    """Los grupos del menú con sus páginas, marcando en la que está la persona."""
    current = request.endpoint or ""
    groups = []
    for title, pages in MENU:
        items = []
        for label, endpoint, icon_name, prefix in pages:
            if not page_exists(endpoint):
                continue
            items.append({
                "label": label,
                "url": url_for(endpoint),
                "icon": icon_name,
                "active": current.startswith(prefix),
                # Los avisos sin leer se ven desde cualquier página.
                "badge": unread_notifications() if endpoint == "web.notifications_list" else 0,
            })
        if items:
            groups.append({"title": title, "pages": items})
    return groups


@bp.app_context_processor
def inject_layout():
    """Lo que toda plantilla de la web puede usar sin que cada página lo pase.

    ``recordar_cuenta`` solo llega en la primera página después de entrar con «Recordar mi correo
    en este equipo»; la plantilla base se lo pasa al navegador para que lo guarde.
    """
    web_user = g.get("web_user")
    return {
        "web_user": web_user,
        "role_labels": ROLE_LABELS,
        "recordar_cuenta": take_account_to_remember(web_user),
    }


# Funciones disponibles en todas las plantillas, también dentro de los macros importados (los
# macros no ven el contexto de la página, pero sí lo global).
for _name, _function in (
    ("csrf_input", csrf_input),
    ("icon", icon),
    ("tone_icon", tone_icon),
    ("filters_open", filters_open),
    ("filter_chips", filter_chips),
    ("upload_help", upload_help),
    ("menu_groups", menu_groups),
    ("new_items", new_items),
    ("initials", initials),
    ("page_exists", page_exists),
    ("page_url", page_url),
    ("unit_brand", unit_brand),
    ("authorization_method_text", texts.authorization_method_text),
    ("badge_info", texts.badge_info),
    ("package_alert_hours", package_alert_hours),
    ("deadline_text", texts.deadline_text),
    ("duration_text", texts.duration_text),
    ("notification_type", texts.notification_type),
    ("plural", texts.plural),
    ("size_text", texts.size_text),
    ("visit_event_text", texts.visit_event_text),
    ("visit_type_text", texts.visit_type_text),
):
    bp.add_app_template_global(_function, _name)

bp.add_app_template_filter(texts.date_es, "date_es")


# --- Errores con el mismo diseño ------------------------------------------------------------------

#: Título y explicación de cada error, en palabras de la administración (nada técnico).
ERROR_TEXTS = {
    400: ("No pudimos procesar la solicitud", "Vuelve a la página anterior e inténtalo de nuevo."),
    403: ("Sin permiso", "Tu cuenta no tiene permiso para ver esta página."),
    404: ("No encontramos esa página", "La dirección no existe o ya no está disponible."),
    405: ("Acción no permitida", "Esa acción no se puede hacer desde esta página."),
    413: ("El archivo es muy grande", "El archivo supera el máximo permitido (12 MB). Elige uno más liviano."),
    429: ("Demasiadas solicitudes", "Espera un momento e inténtalo de nuevo."),
    500: (
        "Algo salió mal",
        "Tuvimos un problema en el servidor. Inténtalo de nuevo; si sigue pasando, avisa al equipo técnico.",
    ),
}

CSRF_TEXT = (
    "El formulario venció",
    "Por seguridad, ese formulario ya no es válido: la sesión venció o el navegador no está guardando "
    "cookies. Recarga la página e inténtalo de nuevo.",
)


def render_error(status, description=None):
    """La página de error de la web para el código HTTP dado, junto con ese código."""
    if status == 400 and description == "csrf":
        title, message = CSRF_TEXT
    else:
        title, message = ERROR_TEXTS.get(status, ERROR_TEXTS[500])
    try:
        # Si el error dejó la transacción a medias, se limpia antes de volver a leer la base.
        db.session.rollback()
        if g.get("web_user") is None:
            # Un error en una ruta que no pidió sesión (por ejemplo, una página que no existe):
            # si quien navega es un administrador con sesión, se le muestra el menú de siempre.
            g.web_user, _reason = current_admin()
        return render_template("web/error.html", status=status, title=title, message=message), status
    except Exception:  # noqa: BLE001 - la página de error nunca debe fallar por segunda vez
        return f"{status} · {title}", status
