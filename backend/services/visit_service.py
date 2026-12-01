"""Visitas: historial con filtros, estadía prevista y nombres de los visitantes del QR.

Aquí están las reglas nuevas de HU-030 a HU-033 (RN-012); las rutas de
routes/security.py solo leen la solicitud y responden. Las funciones lanzan
ApiError con un mensaje claro y ninguna hace commit.
"""

import re
from datetime import date, timedelta

from sqlalchemy.orm import selectinload

from errors import ApiError
from extensions import db
from models import User, Visit, VisitEvent
from services.unit_rules import current_rules
from time_utils import colombia_day_to_utc, colombia_today

#: Largo máximo del nombre de un visitante, igual que el de la visita.
MAX_VISITOR_NAME_LENGTH = 120

VISIT_STATUSES = ("pendiente", "aprobada", "rechazada")


# ---------------------------------------------------------------------------
# Estadía prevista (HU-031)
# ---------------------------------------------------------------------------

def expected_stay(value):
    """Lee la estadía prevista en minutos; None si no se indicó. Un valor inválido da error 400.

    El máximo lo fija la administración (reglas de la unidad: ``visitMaxStayDays``).
    """
    if value is None:
        return None
    max_days = current_rules().visit_max_stay_days
    max_minutes = max_days * 24 * 60
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 1 <= value <= max_minutes
    ):
        raise ApiError(
            f"La estadía prevista debe ser un número entero de minutos entre 1 y {max_minutes} ({max_days} días)."
        )
    return value


# ---------------------------------------------------------------------------
# Nombres de los visitantes de un QR (HU-033)
# ---------------------------------------------------------------------------

#: Hasta cuántos días antes la administración puede anunciar un técnico o contratista.
EXPECTED_MAX_DAYS_AHEAD = 90


def expected_day(value):
    """El día AAAA-MM-DD en que llega un técnico esperado: hoy o hasta 90 días después."""
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        parsed = None
    if parsed is None or parsed.isoformat() != value:
        raise ApiError("El día en que llega debe ser una fecha AAAA-MM-DD.")
    today = colombia_today()
    if parsed < today:
        raise ApiError("El día en que llega no puede ser un día que ya pasó.")
    if parsed > today + timedelta(days=EXPECTED_MAX_DAYS_AHEAD):
        raise ApiError(f"Solo se pueden anunciar visitas hasta {EXPECTED_MAX_DAYS_AHEAD} días antes.")
    return parsed.isoformat()


def expected_hour(value):
    """La hora HH:MM en que llega (opcional)."""
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        raise ApiError("La hora debe tener el formato HH:MM.")
    hours, minutes = value[:2], value[3:]
    if not (hours.isdigit() and minutes.isdigit() and int(hours) < 24 and int(minutes) < 60):
        raise ApiError("La hora debe tener el formato HH:MM.")
    return value


def clean_visitor_names(value, max_people):
    """Lee los nombres que el residente escribió al crear el QR.

    Devuelve una lista sin espacios de más ni nombres repetidos (sin importar
    mayúsculas). No puede haber más nombres que personas en el QR.
    """
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ApiError("Los nombres de los visitantes deben ser una lista de textos.")
    names = []
    for item in value:
        name = " ".join(item.split())
        if not name:
            continue
        if len(name) > MAX_VISITOR_NAME_LENGTH:
            raise ApiError(f"Cada nombre puede tener hasta {MAX_VISITOR_NAME_LENGTH} caracteres.")
        if name.casefold() not in {existing.casefold() for existing in names}:
            names.append(name)
    if len(names) > max_people:
        raise ApiError(
            f"Escribiste {len(names)} nombres pero el QR es para {max_people} "
            f"{'persona' if max_people == 1 else 'personas'}."
        )
    return names


_NAME_LETTERS = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' .-]+$")
_DOCUMENT = re.compile(r"^[A-Za-z0-9]{5,15}$")


def clean_qr_visitors(value, max_people):
    """Lee los visitantes del QR con su nombre y su documento, los dos obligatorios y revisados.

    El nombre debe tener nombre y apellido (solo letras); el documento, de 5 a 15 letras o números
    (cédula, tarjeta de identidad, cédula de extranjería o pasaporte). No puede haber más que personas
    en el QR, ni nombres o documentos repetidos.
    """
    if not isinstance(value, list) or not value:
        raise ApiError("Escribe el nombre y el documento de cada persona del QR.")
    visitors, seen_names, seen_documents = [], set(), set()
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise ApiError("Cada visitante debe traer nombre y documento.")
        name = " ".join(str(item.get("name") or "").split())
        document = "".join(str(item.get("document") or "").split()).replace(".", "").replace("-", "").upper()
        if len(name.split()) < 2 or not _NAME_LETTERS.match(name):
            raise ApiError(f"Persona {index}: escribe nombre y apellido, solo con letras.")
        if len(name) > MAX_VISITOR_NAME_LENGTH:
            raise ApiError(f"Persona {index}: el nombre puede tener hasta {MAX_VISITOR_NAME_LENGTH} caracteres.")
        if not _DOCUMENT.match(document):
            raise ApiError(f"Persona {index}: el documento debe tener de 5 a 15 letras o números, sin espacios.")
        if name.casefold() in seen_names or document in seen_documents:
            raise ApiError(f"Persona {index}: ya está en la lista.")
        seen_names.add(name.casefold())
        seen_documents.add(document)
        visitors.append({"name": name, "document": document})
    if len(visitors) > max_people:
        raise ApiError(
            f"Escribiste {len(visitors)} personas pero el QR es para {max_people} "
            f"{'persona' if max_people == 1 else 'personas'}."
        )
    return visitors


def clean_qr_vehicle(value):
    """El vehículo en el que llegan (opcional): tipo, placa colombiana y, si se quiere, marca y color."""
    if value in (None, {}):
        return None
    if not isinstance(value, dict):
        raise ApiError("El vehículo debe traer el tipo y la placa.")
    from services.vehicle_service import clean_plate

    vehicle_type = value.get("type") or "carro"
    if vehicle_type not in ("carro", "moto"):
        raise ApiError("El tipo de vehículo debe ser «carro» o «moto».")
    texts = {}
    for key, limit, label in (("brand", 40, "La marca"), ("color", 30, "El color")):
        text = value.get(key)
        if text is not None and not isinstance(text, str):
            raise ApiError(f"{label} debe ser texto.")
        text = " ".join((text or "").split())
        if len(text) > limit:
            raise ApiError(f"{label} puede tener hasta {limit} caracteres.")
        texts[key] = text or None
    return {"type": vehicle_type, "plate": clean_plate(value.get("plate")), **texts}


def pending_visitor_names(qr_pass):
    """Los nombres del QR que todavía no tienen una visita registrada con ese nombre."""
    registered = {visit.visitor_name.casefold() for visit in qr_pass.visits}
    return [name for name in qr_pass.names if name.casefold() not in registered]


# ---------------------------------------------------------------------------
# Historial de visitas (HU-030 y HU-032)
# ---------------------------------------------------------------------------

def _day(value, label):
    """Lee una fecha AAAA-MM-DD de la URL; None si no viene."""
    if value in (None, ""):
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        parsed = None
    if parsed is None or parsed.isoformat() != value:
        raise ApiError(f"El filtro '{label}' debe ser una fecha AAAA-MM-DD.")
    return parsed


def filtered_visits(
    user, status=None, search=None, apartment_id=None, date_from=None, date_to=None, inside=None
):
    """Las visitas que puede ver el usuario con los filtros del historial, sin orden y sin datos cargados.

    El administrador y el guardia ven todas; el residente, solo las de su apartamento (CA-HU-030-02).
    date_from y date_to son días de Colombia, ambos incluidos. inside=True deja las que entraron y no
    tienen salida (HU-032). Sirve de base para el historial (``visits_query``) y para la lista liviana
    de la web (``visit_view``).
    """
    query = Visit.query
    if user.role == "RESIDENT":
        if user.apartment_id is None:
            query = query.filter(Visit.resident_id == user.id)
        else:
            # Por el apartamento que la visita guardó al registrarse, no por el actual de quien la
            # autorizó: si ese residente se muda, su historial no pasa al hogar nuevo.
            query = query.filter(Visit.apartment_id == user.apartment_id)
            if user.apartment_since is not None:
                # Quien llega a un apartamento no ve lo que se registró antes de llegar.
                query = query.filter(Visit.created_at >= user.apartment_since)
    if status:
        if status not in VISIT_STATUSES:
            raise ApiError("Estado de visita inválido.")
        query = query.filter(Visit.approval_status == status)
    if apartment_id is not None:
        query = query.filter(Visit.apartment_id == apartment_id)
    first_day, last_day = _day(date_from, "from"), _day(date_to, "to")
    if first_day and last_day and first_day > last_day:
        raise ApiError("La fecha inicial no puede ser posterior a la final.")
    if first_day:
        query = query.filter(Visit.created_at >= colombia_day_to_utc(first_day))
    if last_day:
        query = query.filter(Visit.created_at < colombia_day_to_utc(last_day + timedelta(days=1)))
    if inside is True:
        query = query.filter(Visit.entered_at.isnot(None), Visit.exited_at.is_(None))
    elif inside is False:
        query = query.filter(db.or_(Visit.entered_at.is_(None), Visit.exited_at.isnot(None)))
    if search:
        pattern = f"%{search}%"
        query = query.join(User, Visit.resident_id == User.id).filter(db.or_(
            Visit.visitor_name.ilike(pattern),
            User.name.ilike(pattern),
            User.last_name.ilike(pattern),
            Visit.apartment.ilike(pattern),
        ))
    return query


def visits_query(
    user, status=None, search=None, apartment_id=None, date_from=None, date_to=None, inside=None
):
    """Las visitas que puede ver el usuario, con los filtros del historial (HU-030), listas para armar.

    Salen de la más reciente a la más antigua; con inside=True, de la que lleva más tiempo dentro a la
    más reciente (HU-032).
    """
    query = filtered_visits(user, status, search, apartment_id, date_from, date_to, inside).options(
        selectinload(Visit.resident),
        selectinload(Visit.guard),
        selectinload(Visit.events).selectinload(VisitEvent.actor),
    )
    if inside is True:
        return query.order_by(Visit.entered_at, Visit.id)
    return query.order_by(Visit.created_at.desc(), Visit.id.desc())
