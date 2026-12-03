import base64
from datetime import date

from flask import Blueprint, g, jsonify, request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import contains_eager, selectinload

from auth import role_required, token_required
from errors import ApiError, error_response
from extensions import db
from models import (
    ANNOUNCEMENT_CATEGORIES,
    Announcement,
    CommonArea,
    Pqrs,
    PqrsMessage,
    PqrsSatisfaction,
    Reservation,
    ReservationMessage,
    ReservationWaitlist,
    User,
)
from routes.common import bool_arg, downloadable, json_body, json_object, page_args, save_changes
from services.announcement_service import (
    announcement_payloads,
    archived_only,
    current_only,
    mark_as_read,
    parse_category,
    parse_category_label,
    parse_expiry,
    parse_tower_id,
    unread_count,
    unread_only,
    visible_announcements,
)
from services.audit_service import add_audit_log
from services import announcement_view, pqrs_service, reservation_view, zone_service
from services.list_view import parse_view
from services.notification_service import notify_residents, notify_user
from services.pqrs_rules import pqrs_event_error
from services.excel_service import (
    MIME_XLSX,
    generate_legal_report_xlsx,
)
from services.reservation_service import (
    ACTIVE_RESERVATION_STATUSES,
    CANCELLABLE_RESERVATION_STATUSES,
    CLOSED_RESERVATION_STATUSES,
    LIMIT_RESERVATION_STATUSES,
    PENDING_RESERVATION_STATUSES,
    month_calendar,
    notify_waitlist,
    reservation_availability,
    reservation_conflicts,
    reservations_of_day,
    waitlist_entry_taken,
    weekly_reservation_count,
)
from services.zone_rules import (
    as_sentence,
    days_text,
    human_date,
    is_maintenance_day,
    WEEKDAY_NAMES,
)
from validators import (
    VALID_PQRS_STATUSES,
    parse_optional_bool,
    require_non_empty_fields,
    validate_future_or_today_date,
    validate_iso_date,
    validate_media_fields,
    validate_time,
)
from time_utils import colombia_today, utc_now

bp = Blueprint("community", __name__, url_prefix="/api")

#: Lo más largo que puede ser el título de un comunicado (lo que cabe en la base de datos).
MAX_ANNOUNCEMENT_TITLE = 150


@bp.post("/admin/archive-history")
@token_required
@role_required("ADMIN")
def archive_history():
    today = colombia_today().isoformat()
    pqrs_items = Pqrs.query.filter(
        Pqrs.status == "resuelta",
        Pqrs.is_archived.is_(False),
    ).all()
    reservations = Reservation.query.filter(
        Reservation.is_archived.is_(False),
        db.or_(
            Reservation.status.in_(("rechazada", "cancelada")),
            Reservation.date < today,
        ),
    ).all()
    archived_at = utc_now()
    for pqrs in pqrs_items:
        pqrs.is_archived = True
        pqrs.archived_at = archived_at
    for reservation in reservations:
        reservation.is_archived = True
        reservation.archived_at = archived_at

    archived_pqrs = len(pqrs_items)
    archived_reservations = len(reservations)
    add_audit_log(
        "history_archive",
        None,
        "archived",
        {
            "archivedPqrsCount": archived_pqrs,
            "archivedReservationsCount": archived_reservations,
        },
    )
    db.session.commit()
    workbook_bytes, _ = generate_legal_report_xlsx()
    return jsonify({
        "message": (
            f"Se archivaron {archived_pqrs} PQRS y {archived_reservations} "
            "reservas en el expediente Excel."
        ),
        "archivedPqrsCount": archived_pqrs,
        "archivedReservationsCount": archived_reservations,
        "fileName": f"Archivo_Historico_DOMUX_{colombia_today().isoformat()}.xlsx",
        "mimeType": MIME_XLSX,
        "base64": base64.b64encode(workbook_bytes).decode("ascii"),
    })


def _media_and_event_error(data, date_key, time_key):
    error = validate_media_fields(data, allow_document=True)
    if error:
        return error
    event_date = data.get(date_key)
    if event_date is not None and (error := validate_iso_date(event_date)):
        return error
    event_time = data.get(time_key)
    if event_time is not None and (error := validate_time(event_time)):
        return error
    return None


def _resident_for_write(data):
    if g.current_user.role == "RESIDENT":
        return g.current_user
    resident_id = data.get("residentId")
    if not isinstance(resident_id, int) or isinstance(resident_id, bool):
        return None
    return User.query.filter_by(id=resident_id, role="RESIDENT").first()


@bp.get("/announcements")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_announcements():
    """Lista los comunicados, del más nuevo al más antiguo, de a 50 por página.

    Por defecto salen los vigentes; con ``archived=true``, los que ya pasaron su
    fecha de vencimiento (HU-060). Un residente solo ve los de toda la unidad y los
    de su torre (HU-061), y puede pedir solo los que no ha leído con ``unread=true``
    (HU-059). Se puede filtrar por ``category``. Los retirados no salen, pero siguen
    guardados en la base. ``unreadCount`` dice cuántos vigentes le faltan por leer.

    Con ``view=summary`` entrega la lista liviana de la web: cada comunicado sin su foto, video o
    audio (en lugar de ``mediaUrl`` dice ``hasMedia``) y, en ``counts``, cuántos hay vigentes y
    cuántos archivados. Esa vista también filtra por ``towerId`` (el número de una torre, o ``unit``
    para los de toda la unidad) y por ``search`` o ``q`` (en el título y en el mensaje).
    """
    user = g.current_user
    view = parse_view(request.args.get("view"))
    archived = bool_arg("archived")
    query = visible_announcements(user)
    if view:
        query = announcement_view.filter_announcements(
            query,
            tower=announcement_view.parse_tower_filter(request.args.get("towerId")),
            search=(request.args.get("search") or request.args.get("q") or "").strip(),
        )
    if request.args.get("category"):
        query = query.filter(Announcement.category == parse_category(request.args["category"]))
    counts = announcement_view.tab_counts(query) if view else None
    query = archived_only(query) if archived else current_only(query)
    if user.role == "RESIDENT" and bool_arg("unread"):
        query = unread_only(query, user)
    page, size = page_args(default_size=50, max_size=200)
    if view:
        return jsonify({
            **announcement_view.summary_page(query, user, page, size),
            "counts": counts,
            "unreadCount": unread_count(user),
        })
    total = query.count()
    items = (
        query.order_by(Announcement.created_at.desc(), Announcement.id.desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )
    return jsonify({
        "announcements": announcement_payloads(items, user),
        "page": page,
        "pageSize": size,
        "total": total,
        "totalPages": (total + size - 1) // size,
        "unreadCount": unread_count(user),
    })


@bp.get("/announcements/<int:announcement_id>")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_announcement(announcement_id):
    """Un comunicado, con lo mismo que trae en la lista.

    Quien lo pide solo recibe los que puede ver (un residente, los de toda la unidad y los de su
    torre); uno retirado o de otra torre responde 404. Con ``view=summary`` va sin el contenido del
    adjunto (en lugar de ``mediaUrl`` dice ``hasMedia``).
    """
    view = parse_view(request.args.get("view"))
    announcement = visible_announcements(g.current_user).filter(
        Announcement.id == announcement_id
    ).first()
    if announcement is None:
        raise ApiError("Anuncio no encontrado", 404)
    data = announcement_payloads([announcement], g.current_user)[0]
    return jsonify({"announcement": announcement_view.without_media(data) if view else data})


@bp.post("/announcements")
@token_required
@role_required("ADMIN")
def create_announcement():
    data, failure = json_body()
    if failure:
        return failure
    validation_error = require_non_empty_fields(
        data,
        (("title", "título"), ("message", "mensaje")),
    )
    if validation_error:
        return error_response(400, validation_error)
    if len(data["title"].strip()) > MAX_ANNOUNCEMENT_TITLE:
        return error_response(400, f"El título no puede pasar de {MAX_ANNOUNCEMENT_TITLE} caracteres.")
    if error := _media_and_event_error(data, "eventDate", "eventTime"):
        return error_response(400, error)
    category = parse_category(data.get("category"))
    category_label = parse_category_label(category, data.get("categoryLabel"))
    tower_id = parse_tower_id(data.get("towerId"))
    expires_at = parse_expiry(data.get("expiresAt"))

    announcement = Announcement(
        title=data["title"].strip(),
        message=data["message"].strip(),
        category=category,
        category_label=category_label,
        tower_id=tower_id,
        expires_at=expires_at,
        event_date=data.get("eventDate"),
        event_time=data.get("eventTime"),
        media_url=data.get("mediaUrl"),
        media_type=data.get("mediaType"),
        media_downloadable=downloadable(data),
        author_id=g.current_user.id,
    )
    db.session.add(announcement)
    notify_residents(
        "Anuncio urgente" if category == "urgente" else "Nuevo anuncio",
        f"{category_label or ANNOUNCEMENT_CATEGORIES[category]}: {announcement.title}",
        "announcement",
        tower_id=tower_id,
    )
    db.session.commit()
    return jsonify({
        "message": "Anuncio publicado",
        "announcement": announcement_payloads([announcement], g.current_user)[0],
    }), 201


@bp.post("/announcements/<int:announcement_id>/read")
@token_required
@role_required("RESIDENT")
def read_announcement(announcement_id):
    """Marca el comunicado como leído por el residente que lo abrió (HU-059).

    Se puede llamar más de una vez: la lectura se anota una sola vez. Un comunicado
    que el residente no puede ver (de otra torre o retirado) responde 404.
    """
    announcement = visible_announcements(g.current_user).filter(
        Announcement.id == announcement_id
    ).first()
    if announcement is None:
        raise ApiError("Anuncio no encontrado", 404)
    mark_as_read(g.current_user, announcement)
    try:
        db.session.commit()
    except IntegrityError:
        # Otra solicitud lo marcó al mismo tiempo: ya quedó leído.
        db.session.rollback()
    return jsonify({
        "message": "Anuncio marcado como leído",
        "announcement": announcement_payloads([announcement], g.current_user)[0],
        "unreadCount": unread_count(g.current_user),
    })


def _retire_announcement(announcement_id):
    """Retira un comunicado sin borrarlo (TT-029, DEC-090 y ADR-013).

    Guarda cuándo y quién lo retiró y lo anota en el registro de auditoría.
    Deja de verse en la app, pero la fila queda en la base para el historial.
    """
    announcement = db.session.get(Announcement, announcement_id)
    if announcement is None:
        return error_response(404, "Anuncio no encontrado")
    if announcement.is_retired:
        return error_response(409, "El anuncio ya estaba retirado.")
    announcement.retire(g.current_user)
    add_audit_log("announcement", announcement.id, "retired", {"title": announcement.title})
    db.session.commit()
    return jsonify({
        "message": "Anuncio retirado. Ya no se ve en la app, pero queda guardado.",
        "announcement": announcement_payloads([announcement], g.current_user)[0],
    })


@bp.put("/announcements/<int:announcement_id>/retire")
@token_required
@role_required("ADMIN")
def retire_announcement(announcement_id):
    """Retira un comunicado (API-COM-04). Solo la administración."""
    return _retire_announcement(announcement_id)


@bp.delete("/announcements/<int:announcement_id>")
@token_required
@role_required("ADMIN")
def delete_announcement(announcement_id):
    """Ruta anterior para quitar un comunicado: ahora también lo retira.

    Se deja para que las versiones viejas de la app sigan funcionando; ya no
    borra nada. La ruta nueva es PUT /api/announcements/<id>/retire.
    """
    return _retire_announcement(announcement_id)


@bp.get("/pqrs")
@token_required
@role_required("ADMIN", "RESIDENT")
def get_pqrs():
    """Las PQRS del residente, o todas las de la unidad si quien consulta es la administración.

    Sin parámetros entrega la lista completa de siempre (con conversación y adjuntos), que es la que
    usa la app. Con ``view=summary`` entrega la lista liviana de la bandeja de la web: sin
    conversación ni adjuntos, paginada (``page`` y ``pageSize``) y con las más urgentes primero.
    Con ``semaphore=verde|amarillo|rojo`` deja solo las que están en curso con ese color de plazo.
    """
    user = g.current_user
    view = parse_view(request.args.get("view"))
    semaphore = pqrs_service.parse_semaphore(request.args.get("semaphore"))
    query = Pqrs.query.join(User, Pqrs.resident_id == User.id)
    include_archived, error = parse_optional_bool(
        request.args.get("includeArchived"), "includeArchived"
    )
    if error:
        return error_response(400, error)
    if include_archived is not True:
        query = query.filter(Pqrs.is_archived.is_(False))
    if user.role == "RESIDENT":
        query = query.filter(Pqrs.resident_id == user.id)
    elif user.role != "ADMIN":
        return error_response(403, "No tienes permiso para ver las PQRS")

    status = request.args.get("status")
    category = request.args.get("category")
    search = (request.args.get("search") or request.args.get("q") or "").strip()
    if status:
        if status not in VALID_PQRS_STATUSES:
            return error_response(400, "Estado de PQRS inválido")
        query = query.filter(Pqrs.status == status)
    resident_id = request.args.get("residentId", type=int)
    if resident_id is not None:
        if user.role != "ADMIN":
            return error_response(403, "Solo administración puede consultar PQRS por residente.")
        resident = db.session.get(User, resident_id)
        if resident_id <= 0 or resident is None or resident.role != "RESIDENT":
            return error_response(404, "Residente no encontrado.")
        query = query.filter(Pqrs.resident_id == resident_id)
    if category:
        query = query.filter(Pqrs.category == category.strip())
    if search:
        pattern = f"%{search}%"
        query = query.filter(db.or_(
            Pqrs.radicado.ilike(pattern),
            Pqrs.subject.ilike(pattern),
            Pqrs.message.ilike(pattern),
            Pqrs.category.ilike(pattern),
            User.name.ilike(pattern),
            User.last_name.ilike(pattern),
            (User.name + " " + User.last_name).ilike(pattern),
            User.apartment.ilike(pattern),
        ))
    if semaphore is not None:
        query = pqrs_service.filter_by_semaphore(query, semaphore)
    if view is not None:
        page, size = page_args(default_size=25, max_size=100)
        return jsonify(pqrs_service.summary_page(query, page, size))
    # La conversación, quien escribió cada mensaje, las calificaciones y el residente se traen junto con
    # la lista: así no se hace una consulta aparte por cada PQRS.
    items = query.options(
        selectinload(Pqrs.conversation).selectinload(PqrsMessage.author),
        selectinload(Pqrs.satisfaction_ratings),
        contains_eager(Pqrs.resident),
    ).order_by(Pqrs.created_at.desc()).all()
    return jsonify({"pqrs": [item.to_dict() for item in items]})


@bp.get("/pqrs/<int:pqrs_id>")
@token_required
@role_required("ADMIN", "RESIDENT")
def get_pqrs_item(pqrs_id):
    """Una PQRS con su conversación. Un residente solo ve las suyas.

    Con ``view=summary`` va sin el contenido de los adjuntos (solo dice cuáles mensajes los tienen),
    para que la web no cargue fotos que no va a mostrar en esa página.
    """
    view = parse_view(request.args.get("view"))
    pqrs = db.session.get(Pqrs, pqrs_id)
    if pqrs is None or (g.current_user.role == "RESIDENT" and pqrs.resident_id != g.current_user.id):
        raise ApiError("PQRS no encontrada", 404)
    data = pqrs_service.detail_dict(pqrs) if view is not None else pqrs.to_dict()
    return jsonify({"pqrs": data})


@bp.post("/pqrs")
@token_required
@role_required("RESIDENT", "ADMIN")
def create_pqrs():
    data, failure = json_body()
    if failure:
        return failure
    validation_error = require_non_empty_fields(
        data,
        (("subject", "asunto"), ("message", "mensaje")),
    )
    if validation_error:
        return error_response(400, validation_error)
    if error := _media_and_event_error(data, "incidentDate", "incidentTime"):
        return error_response(400, error)
    if g.current_user.role not in ("RESIDENT", "ADMIN"):
        return error_response(403, "No tienes permiso para crear PQRS")
    resident = _resident_for_write(data)
    if resident is None:
        return error_response(400, "Selecciona un residente válido")
    if (
        g.current_user.role == "RESIDENT"
        and g.current_user.is_minor
        and not g.current_user.parental_consent
    ):
        return error_response(
            403,
            "Las cuentas de menores de edad sin autorización parental están en modo consulta y no pueden radicar PQRS.",
        )
    if g.current_user.role == "RESIDENT":
        active_pqrs_count = Pqrs.query.filter(
            Pqrs.resident_id == resident.id,
            Pqrs.status.in_(("abierta", "en_proceso")),
            Pqrs.is_archived.is_(False),
        ).count()
        if active_pqrs_count >= 3:
            return error_response(
                409,
                "Límite alcanzado: ya tienes 3 PQRS activas en trámite. Espera a que sean resueltas.",
            )
    category = data.get("category", "Petición")
    if not isinstance(category, str):
        return error_response(400, "La categoría debe ser texto")
    if error := pqrs_event_error(category.strip(), data.get("incidentDate"), data.get("incidentTime")):
        return error_response(400, error)

    pqrs = Pqrs(
        resident_id=resident.id,
        created_by_admin_id=g.current_user.id if g.current_user.role == "ADMIN" else None,
        category=category.strip(),
        subject=data["subject"].strip(),
        message=data["message"].strip(),
        incident_date=data.get("incidentDate"),
        incident_time=data.get("incidentTime"),
        media_url=data.get("mediaUrl"),
        media_type=data.get("mediaType"),
        media_downloadable=downloadable(data),
    )
    db.session.add(pqrs)
    db.session.flush()
    pqrs.conversation.append(PqrsMessage(
        author_id=g.current_user.id,
        author_role=g.current_user.role,
        message=data["message"].strip(),
        media_url=data.get("mediaUrl"),
        media_type=data.get("mediaType"),
        media_downloadable=downloadable(data),
    ))
    if g.current_user.role == "ADMIN":
        notify_user(
            resident.id,
            "Nueva PQRS registrada",
            f"Administración registró una PQRS a tu nombre: {pqrs.subject}.",
            "pqrs",
        )
    add_audit_log("PQRS", pqrs.id, "created")
    db.session.commit()
    return jsonify({"message": "PQRS enviada", "pqrs": pqrs.to_dict()}), 201


@bp.put("/pqrs/<int:pqrs_id>/respond")
@token_required
@role_required("ADMIN")
def respond_pqrs(pqrs_id):
    data, failure = json_body()
    if failure:
        return failure
    if "status" not in data or data["status"] not in VALID_PQRS_STATUSES:
        return error_response(400, "Estado de PQRS inválido")
    response_text = data.get("adminResponse")
    if not isinstance(response_text, str) or not response_text.strip():
        return error_response(400, "Escribe una respuesta antes de actualizar la PQRS.")
    if error := validate_media_fields(data, allow_document=True):
        return error_response(400, error)

    pqrs = db.session.get(Pqrs, pqrs_id)
    if pqrs is None:
        return error_response(404, "PQRS no encontrada")
    if data["status"] == "resuelta" and not response_text.strip():
        return error_response(400, "No puedes resolver una PQRS sin escribir una respuesta.")
    previous_status = pqrs.status
    pqrs.status = data["status"]
    pqrs.admin_response = response_text.strip()
    if previous_status != pqrs.status:
        pqrs.updated_at = utc_now()
    pqrs.conversation.append(PqrsMessage(
        author_id=g.current_user.id,
        author_role="ADMIN",
        message=response_text.strip(),
        media_url=data.get("mediaUrl"),
        media_type=data.get("mediaType"),
        media_downloadable=downloadable(data),
    ))
    add_audit_log(
        "PQRS",
        pqrs.id,
        "responded",
        {"status": pqrs.status},
    )
    if previous_status != pqrs.status:
        add_audit_log(
            "PQRS",
            pqrs.id,
            "status_changed",
            {"previousStatus": previous_status, "status": pqrs.status},
        )
    notify_user(
        pqrs.resident_id,
        "Actualización de PQRS",
        f"Tu solicitud '{pqrs.subject}' ahora está {pqrs.status}.",
        "pqrs",
    )
    db.session.commit()
    return jsonify({"message": "PQRS actualizada", "pqrs": pqrs.to_dict()})


#: Tope de una conversación (PQRS o reserva) para quien escribe como residente: sin tope, una sola persona
#: podía llenar la base con archivos de 6 MB y dejar al servidor sin memoria al cargar la conversación.
MAX_CONVERSATION_MESSAGES = 200
#: Largo máximo del texto de un mensaje: sin él, un solo mensaje podía pesar casi lo que permite la solicitud.
MAX_MESSAGE_CHARS = 2000
MAX_CONVERSATION_ATTACHMENT_BYTES = 60 * 1024 * 1024


def conversation_full_error(model, parent_column, parent_id, adding_attachment):
    """El texto de error si la conversación ya no admite más mensajes del residente, o None."""
    count, attachment_chars = db.session.query(
        func.count(model.id), func.coalesce(func.sum(func.length(model.media_url)), 0)
    ).filter(parent_column == parent_id).one()
    if count >= MAX_CONVERSATION_MESSAGES:
        return "Esta conversación llegó al máximo de mensajes. Escribe a la administración por otra PQRS."
    # El archivo queda guardado como texto base64: pesa un tercio más que el archivo.
    if adding_attachment and attachment_chars >= MAX_CONVERSATION_ATTACHMENT_BYTES * 4 // 3:
        return "Esta conversación llegó al máximo de archivos adjuntos. Escribe sin adjunto o abre otra PQRS."
    return None


@bp.post("/pqrs/<int:pqrs_id>/messages")
@token_required
@role_required("RESIDENT")
def add_pqrs_message(pqrs_id):
    data, failure = json_body()
    if failure:
        return failure
    if error := validate_media_fields(data, allow_document=True):
        return error_response(400, error)
    message = data.get("message")
    if message is not None and not isinstance(message, str):
        return error_response(400, "El mensaje debe ser texto.")
    if message is not None and len(message) > MAX_MESSAGE_CHARS:
        return error_response(400, f"El mensaje no puede tener más de {MAX_MESSAGE_CHARS} caracteres.")
    if not (message and message.strip()) and not data.get("mediaUrl"):
        return error_response(400, "Escribe un mensaje o adjunta un archivo.")

    pqrs = db.session.get(Pqrs, pqrs_id)
    if pqrs is None:
        return error_response(404, "PQRS no encontrada")
    if pqrs.resident_id != g.current_user.id:
        return error_response(403, "Solo puedes responder tus propias PQRS.")
    if full := conversation_full_error(PqrsMessage, PqrsMessage.pqrs_id, pqrs.id, bool(data.get("mediaUrl"))):
        return error_response(409, full)

    was_resolved = pqrs.status == "resuelta"
    if was_resolved:
        pqrs.status = "abierta"
        pqrs.updated_at = utc_now()
    pqrs.conversation.append(PqrsMessage(
        author_id=g.current_user.id,
        author_role="RESIDENT",
        message=message.strip() if message and message.strip() else None,
        media_url=data.get("mediaUrl"),
        media_type=data.get("mediaType"),
        media_downloadable=downloadable(data),
    ))
    add_audit_log("PQRS", pqrs.id, "responded")
    if was_resolved:
        add_audit_log(
            "PQRS",
            pqrs.id,
            "status_changed",
            {"previousStatus": "resuelta", "status": "abierta"},
        )
    if was_resolved:
        admins = User.query.filter_by(role="ADMIN", is_active=True).all()
        for admin in admins:
            notify_user(
                admin.id,
                "PQRS reabierta",
                f"El residente respondió la PQRS '{pqrs.subject}', que volvió a estado abierta.",
                "pqrs",
            )
    db.session.commit()
    return jsonify({"message": "Mensaje agregado", "pqrs": pqrs.to_dict()}), 201


@bp.put("/pqrs/<int:pqrs_id>/satisfaction")
@token_required
@role_required("RESIDENT")
def rate_pqrs(pqrs_id):
    data, failure = json_body()
    if failure:
        return failure
    rating = data.get("rating")
    if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
        return error_response(400, "La calificación debe ser un número entre 1 y 5.")
    comment = data.get("comment")
    if comment is not None and not isinstance(comment, str):
        return error_response(400, "El comentario debe ser texto.")

    pqrs = db.session.get(Pqrs, pqrs_id)
    if pqrs is None:
        return error_response(404, "PQRS no encontrada")
    if pqrs.resident_id != g.current_user.id:
        return error_response(403, "Solo puedes calificar tus propias PQRS.")
    if pqrs.status != "resuelta":
        return error_response(400, "Solo puedes calificar una PQRS resuelta.")

    rated_this_cycle = None
    if pqrs.updated_at:
        rated_this_cycle = PqrsSatisfaction.query.filter(
            PqrsSatisfaction.pqrs_id == pqrs.id,
            PqrsSatisfaction.created_at >= pqrs.updated_at,
        ).order_by(PqrsSatisfaction.created_at.desc(), PqrsSatisfaction.id.desc()).first()
    if rated_this_cycle is None:
        rated_this_cycle = PqrsSatisfaction(pqrs_id=pqrs.id)
        db.session.add(rated_this_cycle)
    rated_this_cycle.rating = rating
    rated_this_cycle.comment = comment.strip() if comment and comment.strip() else None
    rated_this_cycle.created_at = utc_now()
    db.session.commit()
    return jsonify({"message": "Calificación guardada", "pqrs": pqrs.to_dict()})


@bp.post("/pqrs/batch/respond")
@token_required
@role_required("ADMIN")
def respond_pqrs_batch():
    data, failure = json_body()
    if failure:
        return failure
    ids = data.get("pqrsIds")
    status = data.get("status")
    message = data.get("message")
    if (
        not isinstance(ids, list)
        or not ids
        or any(not isinstance(pqrs_id, int) or isinstance(pqrs_id, bool) or pqrs_id <= 0 for pqrs_id in ids)
    ):
        return error_response(400, "Selecciona una o más PQRS válidas.")
    if len(set(ids)) != len(ids):
        return error_response(400, "La selección contiene PQRS repetidas.")
    if status not in ("en_proceso", "resuelta"):
        return error_response(400, "El estado debe ser 'en_proceso' o 'resuelta'.")
    if not isinstance(message, str) or not message.strip():
        return error_response(400, "Escribe una respuesta para todas las PQRS seleccionadas.")
    if error := validate_media_fields(data, allow_document=True):
        return error_response(400, error)

    pqrs_items = Pqrs.query.filter(Pqrs.id.in_(ids)).all()
    if len(pqrs_items) != len(ids):
        found_ids = {item.id for item in pqrs_items}
        missing_ids = [pqrs_id for pqrs_id in ids if pqrs_id not in found_ids]
        return jsonify({
            "error": "Algunas PQRS ya no existen; no se actualizó ninguna.",
            "status": 404,
            "failedPqrsIds": missing_ids,
            "updatedCount": 0,
        }), 404
    categories = {item.category or "Petición" for item in pqrs_items}
    if len(categories) != 1:
        return error_response(400, "La respuesta por lotes solo permite PQRS de la misma categoría.")

    resident_ids = {item.resident_id for item in pqrs_items}
    for pqrs in pqrs_items:
        previous_status = pqrs.status
        pqrs.status = status
        pqrs.admin_response = message.strip()
        if previous_status != status:
            pqrs.updated_at = utc_now()
        pqrs.conversation.append(PqrsMessage(
            author_id=g.current_user.id,
            author_role="ADMIN",
            message=message.strip(),
            media_url=data.get("mediaUrl"),
            media_type=data.get("mediaType"),
            media_downloadable=downloadable(data),
        ))
        add_audit_log("PQRS", pqrs.id, "responded", {"status": status})
        if previous_status != status:
            add_audit_log(
                "PQRS",
                pqrs.id,
                "status_changed",
                {"previousStatus": previous_status, "status": status},
            )
    for resident_id in resident_ids:
        notify_user(
            resident_id,
            "Actualización de PQRS",
            f"Administración respondió {sum(item.resident_id == resident_id for item in pqrs_items)} "
            "de tus solicitudes.",
            "pqrs",
        )
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({
            "error": "No se pudo guardar la respuesta; ninguna PQRS fue modificada.",
            "status": 500,
            "failedPqrsIds": ids,
            "updatedCount": 0,
        }), 500
    return jsonify({
        "message": "Las PQRS seleccionadas fueron actualizadas.",
        "updatedCount": len(pqrs_items),
        "pqrsIds": ids,
    })


def _zone(area_id):
    """La zona común con ese id (vigente o retirada); si no existe, error 404."""
    area = db.session.get(CommonArea, area_id)
    if area is None:
        raise ApiError("Zona común no encontrada", 404)
    return area


@bp.get("/common-areas")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_common_areas():
    """Las zonas comunes con sus reglas de reserva (horario, franjas, aforo, plazos...) y si están abiertas.

    Las retiradas no se ofrecen; la administración puede pedirlas con ``includeRetired=true`` y, en ese
    caso, ve además cuántas reservas próximas tiene cada zona.
    """
    is_admin = g.current_user.role == "ADMIN"
    include_retired = bool_arg("includeRetired") is True and is_admin
    items = [area.to_dict() for area in zone_service.active_zones(include_retired=include_retired)]
    if is_admin:
        counts = zone_service.upcoming_counts()
        for item in items:
            item["upcomingReservations"] = counts.get(item["id"], 0)
    return jsonify({"areas": items})


@bp.post("/common-areas")
@token_required
@role_required("ADMIN")
def create_common_area():
    """Agrega una zona común a la unidad (DEC-032). Solo la administración.

    Lleva el nombre y, si se quiere, las reglas de reserva; las que no se envíen quedan por defecto.
    """
    area = zone_service.create_zone(json_object(required=True), g.current_user)
    save_changes("Ya existe una zona común con ese nombre.")
    return jsonify({"message": "Zona común creada", "area": area.to_dict()}), 201


@bp.put("/common-areas/<int:area_id>/rules")
@token_required
@role_required("ADMIN")
def update_common_area_rules(area_id):
    """Cambia el nombre y las reglas de una zona común (HU-055, RN-022). Solo la administración.

    Solo se cambian los datos que vienen en la solicitud. Las reservas nuevas usan
    las reglas desde ese momento; las que ya existen no se tocan.
    """
    area = zone_service.update_zone(_zone(area_id), json_object(required=True), g.current_user)
    save_changes("Ya existe una zona común con ese nombre.")
    return jsonify({"message": "Reglas de la zona actualizadas", "area": area.to_dict()})


@bp.post("/common-areas/<int:area_id>/close")
@token_required
@role_required("ADMIN")
def close_common_area(area_id):
    """Cierra una zona con el motivo que verán quienes la consulten (por ejemplo, una falla).

    Mientras esté cerrada no recibe reservas nuevas. Las que ya tenía se mantienen y la administración
    recibe un aviso con cuántas son. Si la zona ya estaba cerrada, solo cambia el motivo.
    """
    area, pending = zone_service.close_zone(_zone(area_id), json_object(), g.current_user)
    save_changes()
    return jsonify({
        "message": "Zona común cerrada",
        "area": area.to_dict(),
        "upcomingReservations": pending,
    })


@bp.post("/common-areas/<int:area_id>/open")
@token_required
@role_required("ADMIN")
def open_common_area(area_id):
    """Vuelve a abrir una zona cerrada: otra vez recibe reservas nuevas."""
    area = zone_service.open_zone(_zone(area_id), g.current_user)
    save_changes()
    return jsonify({"message": "Zona común abierta", "area": area.to_dict()})


@bp.delete("/common-areas/<int:area_id>")
@token_required
@role_required("ADMIN")
def retire_common_area(area_id):
    """Retira una zona que ya no existe en la unidad. No se borra: deja de ofrecerse (ADR-013).

    Con reservas próximas no se puede (409): primero se cancelan desde Reservas.
    """
    area = zone_service.retire_zone(_zone(area_id), g.current_user)
    save_changes()
    return jsonify({"message": "Zona común retirada", "area": area.to_dict()})


@bp.get("/reservations")
@token_required
@role_required("ADMIN", "RESIDENT")
def get_reservations():
    """Las reservas del residente, o todas las de la unidad si quien consulta es la administración.

    Sin parámetros entrega la lista completa de siempre (con conversación y adjuntos), que es la que
    usa la app. Con ``view=summary`` entrega la lista liviana de la web: sin conversación ni adjuntos,
    paginada (``page`` y ``pageSize``), con lo que más urge primero y con el número de reservas de cada
    estado en ``counts``. Los filtros ``status`` (un estado o «por_aprobar»), ``commonAreaId``,
    ``dateFrom``, ``dateTo`` y ``q`` valen en las dos vistas.
    """
    user = g.current_user
    view = parse_view(request.args.get("view"))
    statuses = reservation_view.parse_status(request.args.get("status"))
    date_from = reservation_view.parse_day(request.args.get("dateFrom"), "dateFrom")
    date_to = reservation_view.parse_day(request.args.get("dateTo"), "dateTo")
    area_id = request.args.get("commonAreaId", type=int)
    search = (request.args.get("search") or request.args.get("q") or "").strip()
    query = Reservation.query.join(User, Reservation.resident_id == User.id).join(
        CommonArea, Reservation.common_area_id == CommonArea.id
    )
    if user.role == "RESIDENT":
        query = query.filter(Reservation.resident_id == user.id)
    elif user.role != "ADMIN":
        return error_response(403, "No tienes permiso para ver las reservas")
    include_archived, error = parse_optional_bool(
        request.args.get("includeArchived"), "includeArchived"
    )
    if error:
        return error_response(400, error)
    if include_archived is not True:
        query = query.filter(Reservation.is_archived.is_(False))
    # Los números de las pestañas cuentan todos los estados: se sacan antes de filtrar por estado.
    unfiltered = reservation_view.filter_reservations(
        query, area_id=area_id, date_from=date_from, date_to=date_to, search=search
    )
    query = reservation_view.filter_reservations(unfiltered, statuses=statuses)
    if view is not None:
        page, size = page_args(default_size=25, max_size=100)
        return jsonify({
            **reservation_view.summary_page(query, page, size),
            "counts": reservation_view.status_counts(unfiltered),
        })
    # Las reservas traen junto con la lista la conversación, quien escribió cada mensaje, el residente
    # y la zona: así no se hace una consulta aparte por cada reserva.
    items = query.options(
        selectinload(Reservation.messages).selectinload(ReservationMessage.author),
        contains_eager(Reservation.resident),
        contains_eager(Reservation.common_area),
    ).order_by(Reservation.created_at.desc()).all()
    return jsonify({"reservations": [item.to_dict() for item in items]})


@bp.get("/reservations/<int:res_id>")
@token_required
@role_required("ADMIN", "RESIDENT")
def get_reservation_item(res_id):
    """Una reserva con su conversación. Un residente solo ve las suyas.

    Con ``view=summary`` va sin el contenido de los adjuntos (solo dice cuáles mensajes los tienen) y
    con ``slotTaken``, para que la web no cargue fotos que no va a mostrar en esa página.
    """
    view = parse_view(request.args.get("view"))
    reservation = db.session.get(Reservation, res_id)
    if reservation is None or (
        g.current_user.role == "RESIDENT" and reservation.resident_id != g.current_user.id
    ):
        raise ApiError("Reserva no encontrada", 404)
    data = reservation_view.detail_dict(reservation) if view is not None else reservation.to_dict()
    return jsonify({"reservation": data})


@bp.get("/reservations/availability")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_reservation_availability():
    """Franjas libres y ocupadas de una zona en un día, según el horario de la zona."""
    common_area_id = request.args.get("commonAreaId", type=int)
    day = request.args.get("date")
    if common_area_id is None or not day:
        return error_response(400, "commonAreaId y date son obligatorios")
    if error := validate_future_or_today_date(day):
        return error_response(400, error)
    area = db.session.get(CommonArea, common_area_id)
    if area is None or area.is_retired:
        return error_response(404, "Zona común no encontrada")

    return jsonify({
        "commonAreaId": common_area_id,
        "date": day,
        # Lo que la app necesita para elegir varias franjas seguidas o el día completo.
        "slotMinutes": area.slot_minutes,
        "maxConsecutiveSlots": area.max_consecutive_slots,
        "allowFullDay": bool(area.allow_full_day),
        "fullDaySlot": area.full_day_slot,
        **reservation_availability(area, day),
    })


@bp.get("/reservations/calendar")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_reservation_calendar():
    common_area_id = request.args.get("commonAreaId", type=int)
    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)
    if common_area_id is None or year is None or month is None:
        return error_response(400, "commonAreaId, year y month son obligatorios.")
    if not 1 <= month <= 12 or not 2000 <= year <= 2100:
        return error_response(400, "El mes o año del calendario no es válido.")
    area = db.session.get(CommonArea, common_area_id)
    if area is None or area.is_retired:
        return error_response(404, "Zona común no encontrada.")
    full_days, closed_days = month_calendar(area, year, month)
    return jsonify({
        "commonAreaId": common_area_id,
        "year": year,
        "month": month,
        "blockedDates": full_days,
        "closedDates": closed_days,
    })


def _closed_zone_message(area, then):
    """Por qué no se puede reservar: la administración cerró la zona y escribió el motivo.

    ``then`` es lo que sigue al motivo, según quien lo lea (reservar o aprobar).
    """
    return f"{area.name} está cerrada por la administración: {as_sentence(area.closed_reason)} {then}"


def _zone_request_error(area, data):
    """Revisa que el horario, el día y el número de personas encajen con las reglas de la zona.

    Aplica a todos, también cuando la administración reserva por un residente:
    un horario fuera de las franjas, más franjas seguidas de las que permite la
    zona (salvo el día completo, si la zona lo permite), un día de mantenimiento o
    más personas que el aforo no son reservas posibles (HU-055 y RN-021).
    """
    span = area.slot_span(data["timeSlot"])
    if span is None:
        return error_response(
            400,
            f"Ese horario no existe en {area.name}: abre de {area.open_time} a {area.close_time}, "
            f"en franjas de {area.slot_minutes} minutos.",
        )
    full_day = data["timeSlot"] == area.full_day_slot
    if span > area.max_consecutive_slots and not (full_day and area.allow_full_day):
        options = (
            "una franja a la vez" if area.max_consecutive_slots == 1
            else f"hasta {area.max_consecutive_slots} franjas seguidas"
        )
        if area.allow_full_day:
            options += " o el día completo"
        return error_response(400, f"En {area.name} se puede reservar {options}.")
    requested_day = date.fromisoformat(data["date"])
    if is_maintenance_day(area.maintenance_weekday, requested_day):
        return error_response(
            400,
            f"{area.name} está cerrada por mantenimiento el {human_date(requested_day)}: "
            f"su mantenimiento es cada {WEEKDAY_NAMES[area.maintenance_weekday]} "
            "(si ese día es festivo, pasa al día siguiente).",
        )
    attendees = data.get("attendees")
    if attendees is not None:
        if isinstance(attendees, bool) or not isinstance(attendees, int) or attendees < 1:
            return error_response(400, "El número de personas debe ser un entero mayor que 0.")
        if area.capacity is not None and attendees > area.capacity:
            return error_response(
                400,
                f"El aforo de {area.name} es de {area.capacity} personas y escribiste {attendees}.",
            )
    return None


def _resident_limit_error(area, resident, data):
    """Revisa la anticipación y los límites diario y semanal del residente en esa zona.

    La administración no pasa por estos límites cuando reserva a nombre de un
    residente. El límite semanal es de cada zona (HU-055); el diario es uno por día.
    """
    requested_day = date.fromisoformat(data["date"])
    days_ahead = (requested_day - colombia_today()).days
    if days_ahead < area.min_advance_days:
        return error_response(
            400,
            f"{area.name} se reserva con al menos {days_text(area.min_advance_days)} de anticipación.",
        )
    if days_ahead > area.max_advance_days:
        return error_response(
            400,
            f"{area.name} se puede reservar con máximo {days_text(area.max_advance_days)} de anticipación.",
        )
    same_day = Reservation.query.filter(
        Reservation.resident_id == resident.id,
        Reservation.date == data["date"],
        Reservation.status.in_(LIMIT_RESERVATION_STATUSES),
        Reservation.is_archived.is_(False),
    ).first()
    if same_day is not None:
        return error_response(
            409,
            "Límite diario alcanzado: solo puedes tener 1 reserva activa o pendiente por día.",
        )
    if weekly_reservation_count(resident.id, area.id, requested_day) >= area.weekly_limit:
        noun = "reserva" if area.weekly_limit == 1 else "reservas"
        return error_response(
            409,
            f"Límite semanal alcanzado: máximo {area.weekly_limit} {noun} por semana en "
            f"{area.name} para permitir el uso equitativo de las zonas comunes.",
        )
    return None


@bp.post("/reservations")
@token_required
@role_required("RESIDENT", "ADMIN")
def create_reservation():
    data, failure = json_body()
    if failure:
        return failure
    if g.current_user.role not in ("RESIDENT", "ADMIN"):
        return error_response(403, "No tienes permiso para crear reservas")
    validation_error = require_non_empty_fields(
        data,
        (("date", "fecha"), ("timeSlot", "horario")),
    )
    if validation_error:
        return error_response(400, validation_error)
    area_id = data.get("commonAreaId")
    if not isinstance(area_id, int) or isinstance(area_id, bool):
        return error_response(400, "Selecciona una zona común válida")
    area = db.session.get(CommonArea, area_id)
    if area is None or area.is_retired:
        return error_response(400, "Selecciona una zona común válida")
    if area.is_closed:
        return error_response(409, _closed_zone_message(area, "Cuando la reabra, podrás reservar de nuevo."))
    if error := validate_future_or_today_date(data["date"]):
        return error_response(400, error)
    if error := _zone_request_error(area, data):
        return error
    message = data.get("message")
    if message is not None and not isinstance(message, str):
        return error_response(400, "El mensaje debe ser texto.")
    if error := validate_media_fields(data, allow_document=True):
        return error_response(400, error)
    resident = _resident_for_write(data)
    if resident is None:
        return error_response(400, "Selecciona un residente válido")
    if (
        g.current_user.role == "RESIDENT"
        and g.current_user.is_minor
        and not g.current_user.parental_consent
    ):
        return error_response(
            403,
            "Los menores de edad requieren autorización parental registrada por administración para solicitar reservas.",
        )
    if g.current_user.role == "RESIDENT" and (error := _resident_limit_error(area, resident, data)):
        return error
    if reservation_conflicts(area.id, data["date"], data["timeSlot"]):
        return error_response(409, "Ese horario ya no está disponible")

    reservation = Reservation(
        resident_id=resident.id,
        created_by_admin_id=g.current_user.id if g.current_user.role == "ADMIN" else None,
        common_area_id=area.id,
        date=data["date"],
        time_slot=data["timeSlot"],
        attendees=data.get("attendees"),
        status="pendiente",
    )
    db.session.add(reservation)
    if (message and message.strip()) or data.get("mediaUrl"):
        reservation.messages.append(ReservationMessage(
            author_id=g.current_user.id,
            author_role=g.current_user.role,
            message=message.strip() if message and message.strip() else None,
            media_url=data.get("mediaUrl"),
            media_type=data.get("mediaType"),
            media_downloadable=downloadable(data),
        ))
    if g.current_user.role == "ADMIN":
        notify_user(
            resident.id,
            "Reserva registrada por administración",
            f"Administración creó una reserva para {area.name} el {reservation.date} "
            f"de {reservation.time_slot}.",
            "reservation",
        )
    else:
        for admin in User.query.filter_by(role="ADMIN", is_active=True).all():
            notify_user(
                admin.id,
                "Nueva solicitud de reserva",
                f"{resident.full_name} solicitó {area.name} el {reservation.date} "
                f"de {reservation.time_slot}.",
                "reservation",
            )
    add_audit_log("RESERVATION", reservation.id, "created")
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if reservation_conflicts(area.id, data["date"], data["timeSlot"]):
            return error_response(409, "Ese horario ya no está disponible")
        raise
    return jsonify({"message": "Reserva creada", "reservation": reservation.to_dict()}), 201


@bp.put("/reservations/<int:res_id>/status")
@token_required
@role_required("ADMIN")
def update_reservation_status(res_id):
    data, failure = json_body()
    if failure:
        return failure
    status = data.get("status")
    if status not in ("aprobada", "rechazada"):
        return error_response(400, "El estado debe ser 'aprobada' o 'rechazada'.")
    reservation = db.session.get(Reservation, res_id)
    if reservation is None:
        return error_response(404, "Reserva no encontrada")
    if reservation.status not in PENDING_RESERVATION_STATUSES:
        return error_response(400, "Solo puedes aprobar o rechazar reservas pendientes.")
    zone = reservation.common_area
    if status in ACTIVE_RESERVATION_STATUSES and zone is not None and zone.is_closed:
        return error_response(
            409, _closed_zone_message(zone, "Reabre la zona para aprobar esta reserva, o recházala.")
        )
    if status in ACTIVE_RESERVATION_STATUSES and reservation_conflicts(
        reservation.common_area_id,
        reservation.date,
        reservation.time_slot,
        exclude_id=reservation.id,
        include_pending=False,
    ):
        return error_response(409, "Ese horario ya no está disponible")

    previous_status = reservation.status
    reservation.status = status
    if previous_status != status:
        add_audit_log(
            "RESERVATION",
            reservation.id,
            "status_changed",
            {"previousStatus": previous_status, "status": status},
        )
    if status in ("aprobada", "rechazada") and status != previous_status:
        notify_user(
            reservation.resident_id,
            "Reserva actualizada",
            f"Tu reserva de {reservation.common_area.name if reservation.common_area else 'la zona'} "
            f"fue {status}.",
            "reservation",
        )
    if status == "rechazada" and previous_status != status:
        notify_waitlist(reservation)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if status in ACTIVE_RESERVATION_STATUSES and reservation_conflicts(
            reservation.common_area_id,
            reservation.date,
            reservation.time_slot,
            include_pending=False,
        ):
            return error_response(409, "Ese horario ya no está disponible")
        raise
    return jsonify({"message": "Reserva actualizada", "reservation": reservation.to_dict()})


@bp.post("/reservations/<int:res_id>/messages")
@token_required
@role_required("RESIDENT", "ADMIN")
def add_reservation_message(res_id):
    data, failure = json_body()
    if failure:
        return failure
    if error := validate_media_fields(data, allow_document=True):
        return error_response(400, error)
    message = data.get("message")
    if message is not None and not isinstance(message, str):
        return error_response(400, "El mensaje debe ser texto.")
    if message is not None and len(message) > MAX_MESSAGE_CHARS:
        return error_response(400, f"El mensaje no puede tener más de {MAX_MESSAGE_CHARS} caracteres.")
    if not (message and message.strip()) and not data.get("mediaUrl"):
        return error_response(400, "Escribe un mensaje o adjunta un archivo.")

    reservation = db.session.get(Reservation, res_id)
    if reservation is None:
        return error_response(404, "Reserva no encontrada.")
    if g.current_user.role == "RESIDENT" and reservation.resident_id != g.current_user.id:
        return error_response(403, "Solo puedes escribir en tus propias reservas.")
    if reservation.status in CLOSED_RESERVATION_STATUSES:
        return error_response(400, "No se puede continuar una conversación de una reserva finalizada.")
    if g.current_user.role == "RESIDENT" and (full := conversation_full_error(
        ReservationMessage, ReservationMessage.reservation_id, reservation.id, bool(data.get("mediaUrl"))
    )):
        return error_response(409, full)

    reservation.messages.append(ReservationMessage(
        author_id=g.current_user.id,
        author_role=g.current_user.role,
        message=message.strip() if message and message.strip() else None,
        media_url=data.get("mediaUrl"),
        media_type=data.get("mediaType"),
        media_downloadable=downloadable(data),
    ))
    add_audit_log("RESERVATION", reservation.id, "responded")
    if g.current_user.role == "ADMIN":
        notify_user(
            reservation.resident_id,
            "Respuesta sobre tu reserva",
            f"Administración respondió sobre la reserva de "
            f"{reservation.common_area.name if reservation.common_area else 'la zona común'}.",
            "reservation",
        )
    else:
        for admin in User.query.filter_by(role="ADMIN", is_active=True).all():
            notify_user(
                admin.id,
                "Nuevo mensaje de reserva",
                f"{g.current_user.full_name} envió un mensaje sobre una reserva "
                f"de {reservation.common_area.name if reservation.common_area else 'una zona común'}.",
                "reservation",
            )
    db.session.commit()
    return jsonify({
        "message": "Mensaje agregado a la reserva.",
        "reservation": reservation.to_dict(),
    }), 201


@bp.get("/reservations/day")
@token_required
@role_required("GUARD", "ADMIN")
def get_reservations_of_day():
    """Las reservas confirmadas de un día, para que portería sepa quién usa cada zona y a qué hora."""
    day = request.args.get("date") or colombia_today().isoformat()
    try:
        date.fromisoformat(day)
    except ValueError:
        return error_response(400, "La fecha debe ser AAAA-MM-DD.")
    items = reservations_of_day(day)
    return jsonify({
        "date": day,
        "reservations": [
            {
                "id": item.id,
                "commonAreaName": item.common_area.name if item.common_area else None,
                "timeSlot": item.time_slot,
                "attendees": item.attendees,
                "residentName": item.resident.full_name if item.resident else None,
                "apartment": item.resident.apartment if item.resident else None,
            }
            for item in items
        ],
    })


@bp.get("/reservations/waitlist")
@token_required
@role_required("RESIDENT")
def get_waitlist():
    """Los horarios que el residente está esperando (solo de hoy en adelante)."""
    today = colombia_today().isoformat()
    entries = (
        ReservationWaitlist.query.filter(
            ReservationWaitlist.resident_id == g.current_user.id, ReservationWaitlist.date >= today
        )
        .order_by(ReservationWaitlist.date, ReservationWaitlist.time_slot)
        .all()
    )
    return jsonify({"waitlist": [entry.to_dict() for entry in entries]})


@bp.post("/reservations/waitlist")
@token_required
@role_required("RESIDENT")
def join_waitlist():
    """Pone al residente en la lista de espera de un horario que hoy está ocupado."""
    data, failure = json_body()
    if failure:
        return failure
    validation_error = require_non_empty_fields(data, (("date", "fecha"), ("timeSlot", "horario")))
    if validation_error:
        return error_response(400, validation_error)
    area_id = data.get("commonAreaId")
    if not isinstance(area_id, int) or isinstance(area_id, bool):
        return error_response(400, "Selecciona una zona común válida")
    area = db.session.get(CommonArea, area_id)
    if area is None or area.is_retired:
        return error_response(400, "Selecciona una zona común válida")
    if error := validate_future_or_today_date(data["date"]):
        return error_response(400, error)
    if error := _zone_request_error(area, data):
        return error
    if not reservation_conflicts(area.id, data["date"], data["timeSlot"]):
        return error_response(409, "Ese horario está libre: resérvalo directamente.")
    if waitlist_entry_taken(g.current_user.id, area.id, data["date"], data["timeSlot"]):
        return error_response(409, "Ya estás en la lista de espera de ese horario.")
    entry = ReservationWaitlist(
        resident_id=g.current_user.id, common_area_id=area.id, date=data["date"], time_slot=data["timeSlot"]
    )
    db.session.add(entry)
    db.session.commit()
    return jsonify({
        "message": "Quedaste en la lista de espera. Te avisamos si el horario se libera.",
        "waitlistEntry": entry.to_dict(),
    }), 201


@bp.delete("/reservations/waitlist/<int:entry_id>")
@token_required
@role_required("RESIDENT")
def leave_waitlist(entry_id):
    """El residente sale de la lista de espera de un horario."""
    entry = db.session.get(ReservationWaitlist, entry_id)
    if entry is None or entry.resident_id != g.current_user.id:
        return error_response(404, "No estás en esa lista de espera.")
    db.session.delete(entry)
    db.session.commit()
    return jsonify({"message": "Saliste de la lista de espera."})


@bp.put("/reservations/<int:res_id>/cancel")
@token_required
@role_required("RESIDENT", "ADMIN")
def cancel_reservation(res_id):
    reservation = db.session.get(Reservation, res_id)
    if reservation is None:
        return error_response(404, "Reserva no encontrada")
    if g.current_user.role == "RESIDENT" and reservation.resident_id != g.current_user.id:
        return error_response(403, "Esa reserva no es tuya")
    if reservation.status not in CANCELLABLE_RESERVATION_STATUSES:
        return error_response(400, "Solo se pueden cancelar reservas pendientes o aprobadas.")
    if g.current_user.role == "RESIDENT" and not reservation.resident_can_cancel:
        area = reservation.common_area
        return error_response(
            400,
            f"El plazo para cancelar ya venció: {area.name} se cancela hasta "
            f"{days_text(area.cancel_deadline_days)} antes de la fecha reservada, es decir, hasta el "
            f"{human_date(reservation.cancel_until)}. Escríbele a administración en la "
            "conversación de la reserva si necesitas cambiarla.",
        )
    previous_status = reservation.status
    reservation.status = "cancelada"
    add_audit_log(
        "RESERVATION",
        reservation.id,
        "status_changed",
        {"previousStatus": previous_status, "status": reservation.status},
    )
    if g.current_user.role == "RESIDENT":
        for admin in User.query.filter_by(role="ADMIN", is_active=True).all():
            notify_user(
                admin.id,
                "Reserva cancelada por residente",
                f"{g.current_user.full_name} canceló la reserva de "
                f"{reservation.common_area.name if reservation.common_area else 'la zona común'} "
                f"del {reservation.date}.",
                "reservation",
            )
    else:
        notify_user(
            reservation.resident_id,
            "Reserva cancelada",
            "Administración canceló tu reserva.",
            "reservation",
        )
    notify_waitlist(reservation)
    db.session.commit()
    return jsonify({"message": "Reserva cancelada", "reservation": reservation.to_dict()})
