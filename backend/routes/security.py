import secrets
from datetime import date, timedelta

from flask import Blueprint, g, jsonify, request

from sqlalchemy.orm import contains_eager, selectinload

from auth import role_required, token_required
from errors import ApiError, error_response
from extensions import db
from models import (
    Notification,
    DevicePushToken,
    PackageItem,
    User,
    Visit,
    VisitEvent,
    VisitQrPass,
)
from routes.common import bool_arg, int_arg, json_body, page_args, paginated
from services import package_service, package_view, vehicle_service, visit_service, visit_view
from services.alert_service import run_alerts
from services.audit_service import add_audit_log
from services.list_view import parse_view
from services.notification_service import notify_user
from services.unit_rules import current_rules
from validators import (
    require_non_empty_fields,
    validate_iso_date,
    validate_media_fields,
    validate_time,
)
from time_utils import colombia_today, to_colombia, utc_now

bp = Blueprint("security", __name__, url_prefix="/api")
VISIT_TYPES = ("visitante", "domiciliario", "contratista")
#: A quién viene la visita: a un residente, a la administración o a la unidad (zonas comunes).
VISIT_DESTINATIONS = ("residente", "administracion", "unidad")
DOCUMENT_MISSING_MESSAGE = (
    "Pide el documento a la persona. Si no lo quiere dar, marca «No quiso darlo»."
)


def _package_metadata_error(data):
    if error := validate_media_fields(data):
        return error
    event_date = data.get("eventDate")
    if event_date is not None and (error := validate_iso_date(event_date)):
        return error
    event_time = data.get("eventTime")
    if event_time is not None and (error := validate_time(event_time)):
        return error
    return None


def _cleanup_expired_packages():
    """Archiva los paquetes entregados hace más días de los que fija la unidad (7 por defecto).

    Solo los oculta de la lista diaria del guardia: siguen en la base y se pueden
    restaurar. Ningún paquete se borra (DEC-090), para responder si alguien
    reclama un pedido perdido; los más viejos los guarda el archivo histórico.
    """
    now = utc_now()
    expired_packages = PackageItem.query.filter(
        PackageItem.status == "entregado",
        PackageItem.is_deleted.is_(False),
        PackageItem.delivered_at < now - timedelta(days=current_rules().delivered_archive_days),
    ).all()
    for package in expired_packages:
        package.is_deleted = True
        package.deleted_at = now
    if expired_packages:
        db.session.commit()


@bp.post("/push-tokens")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def register_push_token():
    data, failure = json_body()
    if failure:
        return failure
    token = data.get("token")
    device_id = data.get("deviceId")
    if not isinstance(token, str) or not token.strip() or len(token) > 255:
        return error_response(400, "El token FCM no es válido.")
    if device_id is not None and (
        not isinstance(device_id, str) or not device_id.strip() or len(device_id) > 120
    ):
        return error_response(400, "El identificador del dispositivo no es válido.")
    normalized_token = token.strip()
    normalized_device_id = device_id.strip() if device_id else None
    if normalized_device_id:
        DevicePushToken.query.filter(
            DevicePushToken.user_id == g.current_user.id,
            DevicePushToken.device_id == normalized_device_id,
            DevicePushToken.token != normalized_token,
        ).delete(synchronize_session=False)
    record = DevicePushToken.query.filter_by(token=normalized_token).first()
    if record is None:
        record = DevicePushToken(
            user_id=g.current_user.id,
            token=normalized_token,
            device_id=normalized_device_id,
        )
        db.session.add(record)
    else:
        record.user_id = g.current_user.id
        record.device_id = normalized_device_id or record.device_id
    db.session.commit()
    return jsonify({"message": "Dispositivo registrado para notificaciones push."}), 201


@bp.delete("/push-tokens")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def delete_push_token():
    data, failure = json_body()
    if failure:
        return failure
    token = data.get("token")
    if not isinstance(token, str) or not token.strip():
        return error_response(400, "El token FCM es obligatorio.")
    DevicePushToken.query.filter_by(
        user_id=g.current_user.id,
        token=token.strip(),
    ).delete(synchronize_session=False)
    db.session.commit()
    return jsonify({"message": "Dispositivo eliminado de notificaciones push."})


@bp.get("/packages")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_packages():
    """Lista los paquetes, del más nuevo al más antiguo.

    Sin ``status`` salen los que no están archivados; con ``status`` solo los de ese estado
    (``por_llegar``, ``pendiente`` o ``entregado``) o, con ``archivados`` (o ``papelera``, el nombre de
    antes), los archivados. Se puede
    buscar con ``search`` o ``q`` y filtrar por ``residentId`` (un residente solo ve los suyos).

    Con ``view=summary`` entrega la lista liviana de la consulta de la web (HU-088): paginada (``page`` y
    ``pageSize``), sin la foto (en lugar de ``mediaUrl`` dice ``hasMedia``) y, en ``counts``, cuántos hay
    de cada estado. Los que esperan en portería salen con el que lleva más tiempo primero; lo demás, de lo
    más reciente a lo más antiguo. Esa vista también acepta ``status=todos``: los de cualquier estado,
    también los archivados.
    """
    _cleanup_expired_packages()
    # Los recordatorios del paquete al dueño se revisan cuando alguien mira los paquetes (no hay reloj aparte).
    run_alerts()
    user = g.current_user
    view = parse_view(request.args.get("view"))
    query = PackageItem.query.join(User, PackageItem.resident_id == User.id)
    if user.role == "RESIDENT":
        query = query.filter(PackageItem.resident_id == user.id)
        requested_resident_id = request.args.get("residentId", type=int)
        if requested_resident_id is not None and requested_resident_id != user.id:
            return error_response(403, "No puedes consultar paquetes de otro residente")
    elif user.role not in ("ADMIN", "GUARD"):
        return error_response(403, "No tienes permiso para ver los paquetes")

    status = package_view.parse_status(request.args.get("status"), allow_all=bool(view))
    resident_id = request.args.get("residentId", type=int)
    if resident_id is not None and user.role != "RESIDENT":
        query = query.filter(PackageItem.resident_id == resident_id)
    query = package_view.filter_search(
        query, (request.args.get("search") or request.args.get("q") or "").strip()
    )
    if view:
        page, size = page_args(default_size=25, max_size=100)
        return jsonify({
            **package_view.summary_page(package_view.filter_status(query, status), status, page, size),
            "counts": package_view.status_counts(query),
        })
    # Con el residente en la misma consulta y lo demás por lotes, la lista no hace
    # una consulta por paquete al armar cada respuesta.
    query = package_view.filter_status(query, status).options(
        contains_eager(PackageItem.resident),
        selectinload(PackageItem.guard),
        selectinload(PackageItem.delivered_by),
        selectinload(PackageItem.pickup_codes),
    )
    items = query.order_by(PackageItem.created_at.desc()).all()
    return jsonify({"packages": [item.to_dict() for item in items]})


@bp.get("/packages/<int:pkg_id>")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_package(pkg_id):
    """Un paquete, con lo mismo que trae en la lista (también si está archivado).

    Un residente solo recibe los suyos; uno ajeno responde 404. Con ``view=summary`` va sin la foto (en
    lugar de ``mediaUrl`` dice ``hasMedia``) y, si está archivado, dice quién lo archivó.
    """
    view = parse_view(request.args.get("view"))
    package = db.session.get(PackageItem, pkg_id)
    user = g.current_user
    if package is None or (user.role == "RESIDENT" and package.resident_id != user.id):
        return error_response(404, "Paquete no encontrado")
    return jsonify({"packageItem": package_view.detail_dict(package) if view else package.to_dict()})


@bp.post("/packages")
@token_required
@role_required("GUARD", "ADMIN")
def register_package():
    data, failure = json_body()
    if failure:
        return failure
    status = data.get("status", "pendiente")
    if status not in ("pendiente", "por_llegar"):
        return error_response(400, "Estado de paquete inválido")
    validation_error = require_non_empty_fields(
        data,
        (("description", "descripción"),),
    )
    if validation_error:
        return error_response(400, validation_error)
    if error := _package_metadata_error(data):
        return error_response(400, error)
    carrier, tracking_number = package_service.clean_shipping(data)
    # La administración no registra paquetes de los residentes (eso lo hace la portería): solo los de la
    # unidad, como repuestos, materiales, plantas o herramientas. Van a nombre de su propia cuenta.
    for_unit = g.current_user.role == "ADMIN"
    if for_unit:
        if data.get("residentId") is not None:
            return error_response(
                403, "La administración solo registra paquetes de la unidad; los de los residentes los registra la portería."
            )
        resident = g.current_user
        if "status" not in data:
            status = "por_llegar"
    else:
        resident_id = data.get("residentId")
        if not isinstance(resident_id, int) or isinstance(resident_id, bool):
            return error_response(400, "Selecciona un residente válido")
        resident = User.query.filter_by(id=resident_id, role="RESIDENT").first()
        if resident is None:
            return error_response(400, "Selecciona un residente válido")
        # Un paquete para un residente se guarda en portería apenas llega: no hace falta que el
        # residente lo acepte. Se registra cuando ya está ahí y la app le avisa que pase por él.
        if status != "pendiente":
            return error_response(
                400,
                "Los paquetes de los residentes se registran cuando llegan: quedan guardados en portería "
                "y la app le avisa al residente.",
            )

    package = PackageItem(
        resident_id=resident.id,
        registered_by=g.current_user.id,
        description=data["description"].strip(),
        carrier=carrier,
        tracking_number=tracking_number,
        status=status,
        # Las horas sin reclamar se cuentan desde que llega a la portería (RN-018).
        arrived_at=utc_now() if status == "pendiente" else None,
        media_url=data.get("mediaUrl"),
        media_type=data.get("mediaType"),
        event_date=data.get("eventDate"),
        event_time=data.get("eventTime"),
        for_unit=for_unit,
    )
    db.session.add(package)
    from_carrier = f" de {carrier}" if carrier else ""
    if for_unit:
        _notify_guards(
            "Paquete esperado para la unidad",
            f"La administración espera «{package.description}»{from_carrier}. Recíbelo en portería.",
            "package",
        )
    else:
        notify_user(
            resident.id,
            "Llegó un paquete para ti",
            f"Llegó «{package.description}»{from_carrier}. Está guardado en portería: pasa a recogerlo.",
            "package",
        )
    db.session.commit()
    return jsonify({"message": "Paquete registrado", "packageItem": package.to_dict()}), 201


def _admin_only_unit_package(package):
    """La administración solo maneja los paquetes de la unidad; los de los residentes son de la portería."""
    if g.current_user.role == "ADMIN" and not package.for_unit:
        return error_response(
            403, "Los paquetes de los residentes los maneja la portería. La administración solo los consulta."
        )
    return None


@bp.put("/packages/<int:pkg_id>/status")
@token_required
@role_required("GUARD", "ADMIN")
def update_package_status(pkg_id):
    data, failure = json_body()
    if failure:
        return failure
    status = data.get("status")
    if status not in ("por_llegar", "pendiente"):
        return error_response(400, "Estado de paquete inválido")
    package = db.session.get(PackageItem, pkg_id)
    if package is None:
        return error_response(404, "Paquete no encontrado")
    if (refused := _admin_only_unit_package(package)) is not None:
        return refused
    if package.status == "entregado":
        return error_response(409, "Este paquete ya fue entregado: su estado no se puede cambiar.")
    if status == "por_llegar" and not package.for_unit:
        return error_response(
            409, "Los paquetes de los residentes quedan guardados en portería: no se pueden pasar a «por llegar»."
        )
    if package.status != status:
        package.status = status
        # Al llegar a la portería empieza a contar el tiempo sin reclamar (RN-018).
        package.arrived_at = utc_now() if status == "pendiente" else None
        if status == "pendiente":
            notify_user(
                package.resident_id,
                "Paquete disponible",
                "Tu paquete ya se encuentra en portería",
                "package",
            )
        db.session.commit()
    return jsonify({"message": "Estado del paquete actualizado.", "packageItem": package.to_dict()})


@bp.delete("/packages/<int:pkg_id>")
@token_required
@role_required("GUARD", "ADMIN")
def delete_package(pkg_id):
    """Archiva un paquete (retiro lógico).

    El paquete no se borra de la base (DEC-090): queda en «Archivados», se puede
    sacar de ahí y lo guarda el archivo histórico. Por eso no existe borrar para
    siempre, ni siquiera desde «Archivados».
    """
    package = db.session.get(PackageItem, pkg_id)
    if package is None:
        return error_response(404, "Paquete no encontrado")
    if (refused := _admin_only_unit_package(package)) is not None:
        return refused
    if package.is_deleted:
        return error_response(
            409,
            "El paquete ya está archivado. Los paquetes no se eliminan para "
            "siempre: se pueden sacar de «Archivados».",
        )
    package.is_deleted = True
    package.deleted_at = utc_now()
    package.deleted_by_id = g.current_user.id
    db.session.commit()
    return jsonify({
        "message": "Paquete archivado. Sigue guardado y se puede sacar de «Archivados».",
        "packageItem": package.to_dict(),
    })


@bp.put("/packages/<int:pkg_id>/restore")
@token_required
@role_required("GUARD", "ADMIN")
def restore_package(pkg_id):
    package = db.session.get(PackageItem, pkg_id)
    if package is None:
        return error_response(404, "Paquete no encontrado")
    if (refused := _admin_only_unit_package(package)) is not None:
        return refused
    package.is_deleted = False
    package.deleted_at = None
    package.deleted_by_id = None
    db.session.commit()
    return jsonify({"message": "Paquete fuera de «Archivados»: vuelve a la lista de la portería.", "packageItem": package.to_dict()})


@bp.put("/packages/<int:pkg_id>/deliver")
@token_required
@role_required("GUARD", "ADMIN")
def deliver_package(pkg_id):
    data, failure = json_body()
    if failure:
        return failure
    package = db.session.get(PackageItem, pkg_id)
    if package is None:
        return error_response(404, "Paquete no encontrado")
    if (refused := _admin_only_unit_package(package)) is not None:
        return refused
    receiver = data.get("receivedBy")
    if receiver is not None and not isinstance(receiver, str):
        return error_response(400, "El nombre de quien recibe debe ser texto.")
    document = data.get("receivedDocument")
    if document is not None and not isinstance(document, str):
        return error_response(400, "El documento de quien recibe debe ser texto.")
    document = (document or "").strip() or None
    if document is not None and len(document) > 30:
        return error_response(400, "El documento de quien recibe es demasiado largo.")
    # «receivedByOwner» llega desde la pantalla nueva de entrega. Si lo recoge el propietario, el
    # nombre y el documento son opcionales; si lo recoge otra persona, los dos son obligatorios.
    # Sin ese dato (versiones anteriores de la app) se pide el nombre, como siempre.
    by_owner = data.get("receivedByOwner")
    if by_owner is not None and not isinstance(by_owner, bool):
        return error_response(400, "Indica si lo recoge el propietario (sí o no).")
    if by_owner is True:
        owner_name = package.resident.full_name if package.resident else ""
        receiver = (receiver or "").strip() or owner_name or "Propietario"
    else:
        if not isinstance(receiver, str) or not receiver.strip():
            return error_response(400, "Escribe el nombre de quien recibe el paquete.")
        if by_owner is False and document is None:
            return error_response(400, "Escribe el documento de quien recoge el paquete.")
    pickup_code = data.get("pickupCode")
    if package.status != "entregado":
        # Con código (QR o PIN) se valida antes de entregar; sin él, el guardia entrega
        # como siempre y el código que hubiera queda anulado (RN-016, HU-048).
        if pickup_code is not None:
            package_service.check_pickup_code(package, pickup_code, g.current_user)
        else:
            package_service.close_active_code(package)
        package.status = "entregado"
        package.delivered_at = utc_now()
        package.delivered_to = receiver.strip()
        package.delivered_to_document = document
        package.delivered_to_owner = by_owner
        package.delivered_by_id = g.current_user.id
        with_code = " con tu código de entrega" if pickup_code is not None else ""
        notify_user(
            package.resident_id,
            "Paquete entregado",
            f"Tu paquete ({package.description or 'sin descripción'}) fue entregado "
            f"a {package.delivered_to}{with_code}.",
            "package",
        )
        db.session.commit()
    return jsonify({"message": "Paquete marcado como entregado", "packageItem": package.to_dict()})


@bp.post("/packages/<int:pkg_id>/pickup-code")
@token_required
@role_required("RESIDENT")
def create_package_pickup_code(pkg_id):
    """El residente genera el código para que otra persona recoja su paquete (HU-048).

    La respuesta trae el QR y el PIN de 6 dígitos; el PIN no se vuelve a mostrar:
    si se pierde, se genera un código nuevo y el anterior queda anulado.
    """
    package = db.session.get(PackageItem, pkg_id)
    if package is None:
        return error_response(404, "Paquete no encontrado")
    code, pin = package_service.create_pickup_code(package, g.current_user)
    db.session.commit()
    return jsonify({
        "message": "Código de entrega generado. Compártelo solo con quien va a recoger el paquete.",
        "pickupCode": {"qrData": f"{package_service.QR_PREFIX}{code.token}", "pin": pin},
        "packageItem": package.to_dict(),
    }), 201


@bp.post("/packages/pickup-lookup")
@token_required
@role_required("GUARD")
def lookup_package_pickup_code():
    """El guardia escanea el QR de un código de entrega, o escribe su PIN, y ve de qué paquete es (HU-048).

    El PIN sirve cuando el QR no se puede leer (pantalla rota, poca luz). El código
    viaja en el cuerpo y no en la dirección, para que no quede en los registros del
    servidor.
    """
    data, failure = json_body()
    if failure:
        return failure
    package = package_service.package_for_pickup_token(data.get("code"), g.current_user)
    return jsonify({"packageItem": package.to_dict()})


@bp.get("/visits")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_visits():
    """Historial de visitas (HU-030).

    El administrador y el guardia ven todas; el residente, solo las de su
    apartamento. Se filtra por status, search, apartmentId, from y to (días de
    Colombia) y, con inside=true, solo las que entraron y no tienen salida (HU-032).

    Con ``view=summary`` entrega la lista liviana de la consulta de la web (HU-088): cada visita sin la
    foto del visitante (en lugar de ``visitorPhotoUrl`` dice ``hasPhoto``) ni sus eventos y, en
    ``counts``, cuántas hay de cada estado y cuántas están dentro (esos números no cuentan el filtro de
    estado ni el de inside).
    """
    view = parse_view(request.args.get("view"))
    filters = {
        "status": request.args.get("status"),
        "search": (request.args.get("search") or "").strip(),
        "apartment_id": int_arg("apartmentId"),
        "date_from": request.args.get("from"),
        "date_to": request.args.get("to"),
        "inside": bool_arg("inside"),
    }
    if view:
        user = g.current_user
        page, size = page_args(default_size=50, max_size=200)
        scope = {**filters, "status": None, "inside": None}
        return jsonify({
            **visit_view.summary_page(
                visit_service.filtered_visits(user, **filters), filters["inside"], page, size
            ),
            "counts": visit_view.counts(visit_service.filtered_visits(user, **scope)),
        })
    query = visit_service.visits_query(g.current_user, **filters)
    return paginated(query, "visits", default_size=50, max_size=200)


@bp.get("/visits/<int:visit_id>")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_visit(visit_id):
    """Una visita con sus eventos (solicitud, autorización, entrada y salida).

    El administrador y el guardia ven cualquiera; el residente, solo las de su apartamento (otra
    responde 404). Con ``view=summary`` va sin la foto del visitante (en lugar de ``visitorPhotoUrl``
    dice ``hasPhoto``).
    """
    view = parse_view(request.args.get("view"))
    visit = visit_service.visits_query(g.current_user).filter(Visit.id == visit_id).first()
    if visit is None:
        return error_response(404, "Visita no encontrada.")
    return jsonify({"visit": visit_view.detail_dict(visit) if view else visit.to_dict()})


def _build_visit(data, vehicle=None):
    """Arma la visita que describe ``data`` y la deja agregada a la sesión, sin guardar ni avisar.

    Devuelve ``(visita, destino, None)`` o ``(None, None, respuesta de error)``. ``vehicle`` trae los
    datos del vehículo con el que llegó (placa, tipo, parqueadero) cuando se registra desde «Vehículos».
    """
    validation_error = require_non_empty_fields(
        data,
        (("visitorName", "nombre del visitante"),),
    )
    if validation_error:
        return None, None, error_response(400, validation_error)
    destination = data.get("destination", "residente")
    if destination not in VISIT_DESTINATIONS:
        return None, None, error_response(400, "El destino debe ser residente, administración o unidad.")
    if destination == "residente":
        resident_id = data.get("residentId")
        if not isinstance(resident_id, int) or isinstance(resident_id, bool):
            return None, None, error_response(400, "Selecciona un residente válido")
        resident = User.query.filter_by(id=resident_id, role="RESIDENT").first()
    else:
        # A la administración o a la unidad: la visita va a nombre de la cuenta de administración
        # (la misma que usan las visitas esperadas) y la decide cualquier administrador.
        resident = User.query.filter_by(role="ADMIN", is_active=True).order_by(User.id).first()
        if resident is None:
            return None, None, error_response(400, "No hay una cuenta de administración activa para recibir esta visita.")
    visit_type = data.get("type")
    if resident is None or visit_type not in VISIT_TYPES:
        return None, None, error_response(400, "Datos incompletos para registrar el ingreso")

    # El guardia siempre pide el documento; si la persona no lo quiere dar, queda anotado así.
    document = data.get("visitorDocument")
    if document is not None and not isinstance(document, str):
        return None, None, error_response(400, "El documento del visitante debe ser texto")
    document = (document or "").strip()
    refused = data.get("documentRefused", False)
    if not isinstance(refused, bool):
        return None, None, error_response(400, "«No quiso darlo» debe ser verdadero o falso.")
    if document and refused:
        return None, None, error_response(400, "Si anotas el documento, no marques «No quiso darlo».")
    if not document and not refused:
        return None, None, error_response(400, DOCUMENT_MISSING_MESSAGE)
    if len(document) > 40:
        return None, None, error_response(400, "El documento del visitante puede tener máximo 40 caracteres.")
    consent = data.get("mediaConsent", False)
    if not isinstance(consent, bool):
        return None, None, error_response(400, "El consentimiento debe ser verdadero o falso.")
    if (document or data.get("mediaUrl")) and not consent:
        return None, None, error_response(400, "Se necesita consentimiento para guardar documento o foto.")
    if data.get("mediaUrl"):
        if error := validate_media_fields(data):
            return None, None, error_response(400, error)
    if data.get("mediaType") and data["mediaType"] != "image":
        return None, None, error_response(400, "La foto del visitante debe ser una imagen.")
    description = data.get("description")
    if description is not None and not isinstance(description, str):
        return None, None, error_response(400, "Los detalles del pedido deben ser texto.")
    stay = visit_service.expected_stay(data.get("expectedStayMinutes"))
    visit = Visit(
        resident_id=resident.id,
        registered_by=g.current_user.id,
        expected_stay_minutes=stay,
        visitor_name=data["visitorName"].strip(),
        visitor_document=document or None,
        document_refused=refused,
        visitor_photo_url=data.get("mediaUrl"),
        visitor_photo_type=data.get("mediaType"),
        media_consent=consent,
        type=visit_type,
        description=description.strip()[:250] if description else None,
        for_unit=destination == "unidad",
        **(vehicle or {}),
    )
    db.session.add(visit)
    visit.events.append(VisitEvent(
        event_type="solicitud",
        method="app",
        actor_id=g.current_user.id,
    ))
    return visit, destination, None


def _notify_new_visit(visit, destination):
    resident_id = visit.resident_id
    if destination == "residente":
        notify_user(
            resident_id,
            "Visitante esperando autorización",
            f"{visit.visitor_name} está en portería para ingresar. "
            "Si se quedará varios días, puedes crear un QR de acceso.",
            "visit",
        )
    else:
        where = "la administración" if destination == "administracion" else "las zonas comunes de la unidad"
        for admin in User.query.filter_by(role="ADMIN", is_active=True).all():
            notify_user(
                admin.id,
                "Visitante esperando autorización",
                f"{visit.visitor_name} está en portería y va a {where}. Autorízalo o recházalo desde Visitas.",
                "visit",
            )


@bp.post("/visits")
@token_required
@role_required("GUARD")
def register_visit():
    data, failure = json_body()
    if failure:
        return failure
    visit, destination, failure = _build_visit(data)
    if failure:
        return failure
    _notify_new_visit(visit, destination)
    db.session.commit()
    return jsonify({"message": "Ingreso registrado", "visit": visit.to_dict()}), 201


@bp.post("/vehicle-arrivals")
@token_required
@role_required("GUARD")
def register_vehicle_arrival():
    """Registra de una vez a las personas que llegan en el mismo vehículo, para un residente.

    Cada persona queda como una visita del residente (pendiente de su autorización, como siempre) y todas
    comparten la placa, el tipo de vehículo y el parqueadero que eligió el guardia. Si una persona no es
    válida no se guarda ninguna. El vehículo entra cuando se autoriza una de las visitas (RN-010).
    """
    data, failure = json_body()
    if failure:
        return failure
    people = data.get("people")
    if not isinstance(people, list) or not people:
        return error_response(400, "Agrega al menos una persona.")
    if len(people) > vehicle_service.MAX_PEOPLE_PER_VEHICLE:
        return error_response(
            400, f"Se pueden registrar hasta {vehicle_service.MAX_PEOPLE_PER_VEHICLE} personas en el mismo vehículo."
        )
    if any(not isinstance(person, dict) for person in people):
        return error_response(400, "Los datos de cada persona deben ser un objeto.")
    vehicle = vehicle_service.arrival_vehicle(data)
    created = []
    for number, person in enumerate(people, start=1):
        person_data = {
            "type": "visitante",
            **person,
            "destination": "residente",
            "residentId": data.get("residentId"),
        }
        visit, destination, failure = _build_visit(person_data, vehicle)
        if failure:
            db.session.rollback()
            message = failure[0].get_json().get("error") or failure[0].get_json().get("message")
            return error_response(400, f"Persona {number}: {message}")
        created.append(visit)
    resident_id = created[0].resident_id
    names = ", ".join(visit.visitor_name for visit in created)
    notify_user(
        resident_id,
        "Visitantes esperando autorización",
        f"Llegaron en vehículo con placa {vehicle['vehicle_plate']}: {names}. Autorízalos o recházalos desde Visitas.",
        "visit",
    )
    db.session.commit()
    count = len(created)
    return jsonify({
        "message": "Visitante registrado." if count == 1 else f"{count} visitantes registrados.",
        "visits": [visit.to_dict() for visit in created],
    }), 201


def _notify_guards(title, message, kind):
    for guard in User.query.filter_by(role="GUARD", is_active=True).all():
        notify_user(guard.id, title, message, kind)


@bp.get("/visits/expected")
@token_required
@role_required("ADMIN", "GUARD")
def get_expected_unit_visits():
    """Técnicos y contratistas que la administración espera y todavía no han entrado (los más próximos primero)."""
    items = (
        Visit.query.filter(
            Visit.for_unit.is_(True),
            Visit.approval_status == "aprobada",
            Visit.entered_at.is_(None),
        )
        .order_by(Visit.expected_date, Visit.expected_time, Visit.id)
        .all()
    )
    return jsonify({"visits": [item.to_dict() for item in items]})


@bp.post("/visits/expected")
@token_required
@role_required("ADMIN")
def register_expected_unit_visit():
    """La administración avisa con anticipación que viene un técnico o contratista a las zonas comunes.

    Ya va autorizada: cuando llega, el guardia solo registra la entrada.
    """
    data, failure = json_body()
    if failure:
        return failure
    validation_error = require_non_empty_fields(
        data,
        (("visitorName", "nombre de quien viene"), ("description", "trabajo que va a hacer"), ("expectedDate", "día en que llega")),
    )
    if validation_error:
        return error_response(400, validation_error)
    day = visit_service.expected_day(data.get("expectedDate"))
    hour = visit_service.expected_hour(data.get("expectedTime"))
    document = data.get("visitorDocument")
    if document is not None and not isinstance(document, str):
        return error_response(400, "El documento debe ser texto.")
    document = (document or "").strip()[:40] or None
    visit = Visit(
        resident_id=g.current_user.id,
        registered_by=g.current_user.id,
        visitor_name=data["visitorName"].strip()[:120],
        visitor_document=document,
        media_consent=bool(document),
        type="contratista",
        description=data["description"].strip()[:250],
        approval_status="aprobada",
        authorization_method="administracion",
        for_unit=True,
        expected_date=day,
        expected_time=hour,
    )
    db.session.add(visit)
    visit.events.append(VisitEvent(event_type="aprobada", method="administracion", actor_id=g.current_user.id))
    when = f"el {day}" + (f" a las {hour}" if hour else "")
    _notify_guards(
        "Técnico esperado",
        f"La administración espera a {visit.visitor_name} {when}: {visit.description}.",
        "visit",
    )
    db.session.commit()
    return jsonify({"message": "Visita esperada registrada", "visit": visit.to_dict()}), 201


@bp.put("/visits/expected/<int:visit_id>/cancel")
@token_required
@role_required("ADMIN")
def cancel_expected_unit_visit(visit_id):
    """La administración cancela un técnico esperado que todavía no ha entrado."""
    visit = db.session.get(Visit, visit_id)
    if visit is None or not visit.for_unit:
        return error_response(404, "Visita esperada no encontrada.")
    if visit.entered_at is not None:
        return error_response(400, "Esta persona ya entró; registra la salida en portería.")
    visit.approval_status = "rechazada"
    visit.events.append(VisitEvent(event_type="rechazada", method="administracion", actor_id=g.current_user.id))
    db.session.commit()
    return jsonify({"message": "Visita esperada cancelada", "visit": visit.to_dict()})


@bp.put("/visits/<int:visit_id>/decision")
@token_required
@role_required("RESIDENT", "ADMIN")
def decide_visit(visit_id):
    """El residente decide sobre las visitas de su apartamento; la administración, sobre las que vienen a ella o a la unidad."""
    data, failure = json_body()
    if failure:
        return failure
    decision = data.get("decision")
    if decision not in ("aprobada", "rechazada"):
        return error_response(400, "La decisión debe ser aprobar o rechazar.")
    visit = db.session.get(Visit, visit_id)
    if visit is None:
        return error_response(404, "Visita no encontrada.")
    if g.current_user.role == "ADMIN":
        # La administración solo decide sobre las visitas que van a ella o a la unidad, nunca sobre las de un apartamento.
        if visit.resident is None or visit.resident.role != "ADMIN":
            return error_response(403, "Solo puedes decidir sobre visitas que vienen a la administración o a la unidad.")
    elif visit.resident_id != g.current_user.id:
        return error_response(403, "Solo puedes decidir sobre visitas dirigidas a tu cuenta.")
    if visit.approval_status != "pendiente":
        return error_response(400, "Esta visita ya tiene una decisión.")
    visit.approval_status = decision
    visit.authorization_method = "administracion" if g.current_user.role == "ADMIN" else "app"
    visit.events.append(VisitEvent(
        event_type=decision,
        method=visit.authorization_method,
        actor_id=g.current_user.id,
    ))
    if g.current_user.role == "ADMIN":
        _notify_guards(
            "La administración respondió",
            f"{'Autorizó' if decision == 'aprobada' else 'Rechazó'} la entrada de {visit.visitor_name}.",
            "visit",
        )
    db.session.commit()
    return jsonify({"message": "Decisión registrada.", "visit": visit.to_dict()})


@bp.put("/visits/<int:visit_id>/authorize-call")
@token_required
@role_required("GUARD")
def authorize_visit_by_call(visit_id):
    visit = db.session.get(Visit, visit_id)
    if visit is None:
        return error_response(404, "Visita no encontrada.")
    if visit.approval_status != "pendiente":
        return error_response(400, "Esta visita ya tiene una decisión.")
    visit.approval_status = "aprobada"
    visit.authorization_method = "llamada"
    visit.events.append(VisitEvent(
        event_type="aprobada",
        method="llamada",
        actor_id=g.current_user.id,
    ))
    db.session.commit()
    return jsonify({"message": "Autorización telefónica registrada.", "visit": visit.to_dict()})


@bp.put("/visits/<int:visit_id>/reject-call")
@token_required
@role_required("GUARD")
def reject_visit_by_call(visit_id):
    """El guardia llamó al apartamento y el residente dijo que no deja entrar a la visita."""
    visit = db.session.get(Visit, visit_id)
    if visit is None:
        return error_response(404, "Visita no encontrada.")
    if visit.approval_status != "pendiente":
        return error_response(400, "Esta visita ya tiene una decisión.")
    visit.approval_status = "rechazada"
    visit.authorization_method = "llamada"
    visit.events.append(VisitEvent(event_type="rechazada", method="llamada", actor_id=g.current_user.id))
    db.session.commit()
    return jsonify({"message": "Quedó registrado que el residente no autorizó la entrada.", "visit": visit.to_dict()})


def _start_stay(visit, stay):
    """Empieza una estadía: la alerta de estadía larga vuelve a quedar pendiente (HU-031).

    Si el guardia anotó una estadía prevista nueva, reemplaza la anterior.
    """
    visit.overstay_alerted_at = None
    if stay is not None:
        visit.expected_stay_minutes = stay


def _auto_qr_for_long_stay(visit):
    """Regla «QR automático para estadías largas»: si la visita se queda varios días, DOMUX le crea un QR.

    Con el QR el visitante entra y sale esos días sin que la portería tenga que llamar al residente cada
    vez. Se crea a nombre del residente, para una persona (el visitante) y con la vigencia de la estadía
    (sin pasar del máximo de días de un QR). Si el residente ya le había hecho un QR vigente, no se repite.
    """
    rules = current_rules()
    stay = visit.expected_stay_minutes
    resident = visit.resident
    if visit.for_unit or visit.qr_pass_id is not None or not stay or resident is None or resident.role != "RESIDENT":
        return None
    if stay < rules.auto_qr_min_stay_days * 24 * 60:
        return None
    today = colombia_today()
    for existing in VisitQrPass.query.filter_by(resident_id=resident.id, revoked=False).all():
        if existing.valid_until >= today.isoformat() and visit.visitor_name in (existing.names or []):
            return None
    days = min(-(-stay // (24 * 60)), rules.qr_max_valid_days) - 1
    qr_pass = VisitQrPass(
        resident_id=resident.id,
        token=secrets.token_urlsafe(32),
        valid_from=today.isoformat(),
        valid_until=(today + timedelta(days=max(days, 0))).isoformat(),
        max_people=1,
    )
    qr_pass.names = [visit.visitor_name]
    db.session.add(qr_pass)
    notify_user(
        resident.id,
        "QR creado para tu visita",
        f"Como {visit.visitor_name} se queda varios días, DOMUX le creó un QR válido hasta el {qr_pass.valid_until}. "
        "Ábrelo en «Mis visitas y mi QR» y compártelo: así entra y sale sin que la portería te llame.",
        "visit",
    )
    return qr_pass


@bp.post("/visits/<int:visit_id>/entry")
@token_required
@role_required("GUARD")
def register_visit_entry(visit_id):
    # El cuerpo es opcional: solo trae la estadía prevista, si el guardia la anota ahora.
    data = request.get_json(silent=True)
    if data is None:
        data = {}
    elif not isinstance(data, dict):
        return error_response(400, "El cuerpo de la solicitud debe ser un objeto JSON válido.")
    stay = visit_service.expected_stay(data.get("expectedStayMinutes"))
    visit = db.session.get(Visit, visit_id)
    if visit is None:
        return error_response(404, "Visita no encontrada.")
    if visit.approval_status != "aprobada":
        return error_response(400, "El residente debe autorizar el ingreso antes de registrar la entrada.")
    if visit.qr_pass_id is not None:
        return error_response(400, "Este visitante debe ingresar usando el QR asociado.")
    if visit.entered_at and not visit.exited_at:
        return error_response(409, "Este visitante ya aparece dentro de la unidad.")
    if visit.exited_at and (
        # «Vuelve hoy» se mide con el día de Colombia, no con el de UTC (TT-031).
        not visit.exit_returning or to_colombia(visit.exited_at).date() < colombia_today()
    ):
        return error_response(400, "El registro indica salida definitiva; crea una nueva solicitud de ingreso.")
    visit.entered_at = utc_now()
    visit.exited_at = None
    visit.exit_returning = False
    _start_stay(visit, stay)
    _auto_qr_for_long_stay(visit)
    method = visit.authorization_method or "app"
    visit.events.append(VisitEvent(
        event_type="entrada",
        method=method,
        actor_id=g.current_user.id,
    ))
    if method != "qr":
        notify_user(
            visit.resident_id,
            "Visitante ingresó",
            f"{visit.visitor_name} ingresó a la unidad.",
            "visit",
        )
    db.session.commit()
    return jsonify({"message": "Entrada registrada.", "visit": visit.to_dict()})


@bp.post("/visits/<int:visit_id>/exit")
@token_required
@role_required("GUARD")
def register_visit_exit(visit_id):
    data, failure = json_body()
    if failure:
        return failure
    returning = data.get("returningToday", False)
    if not isinstance(returning, bool):
        return error_response(400, "returningToday debe ser verdadero o falso.")
    visit = db.session.get(Visit, visit_id)
    if visit is None:
        return error_response(404, "Visita no encontrada.")
    if visit.entered_at is None or visit.exited_at is not None:
        return error_response(400, "El visitante no figura actualmente dentro.")
    visit.exited_at = utc_now()
    visit.exit_returning = returning
    method = visit.authorization_method or "app"
    visit.events.append(VisitEvent(
        event_type="salida",
        method=method,
        actor_id=g.current_user.id,
        returning_today=returning,
    ))
    if method != "qr":
        notify_user(
            visit.resident_id,
            "Visitante salió",
            f"{visit.visitor_name} salió de la unidad.",
            "visit",
        )
    db.session.commit()
    return jsonify({"message": "Salida registrada.", "visit": visit.to_dict()})


@bp.post("/visits/qr-passes")
@token_required
@role_required("RESIDENT", "ADMIN")
def create_visit_qr_pass():
    """Crea un QR de visitas. La administración lo puede crear a nombre de un residente (atención asistida)."""
    data, failure = json_body()
    if failure:
        return failure
    by_admin = g.current_user.role == "ADMIN"
    if by_admin:
        resident_id = data.get("residentId")
        owner = (
            User.query.filter_by(id=resident_id, role="RESIDENT", is_active=True).first()
            if isinstance(resident_id, int) and not isinstance(resident_id, bool)
            else None
        )
        if owner is None:
            return error_response(400, "Selecciona un residente válido")
    else:
        owner = g.current_user
    try:
        valid_from = date.fromisoformat(data.get("validFrom", ""))
        valid_until = date.fromisoformat(data.get("validUntil", ""))
    except (TypeError, ValueError):
        return error_response(400, "Indica fechas válidas para el QR.")
    today = colombia_today()
    if valid_from < today or valid_until < valid_from:
        return error_response(400, "El período del QR debe ser actual o futuro.")
    rules = current_rules()
    if (valid_until - valid_from).days >= rules.qr_max_valid_days:
        return error_response(400, f"El QR puede tener una duración máxima de {rules.qr_max_valid_days} días.")
    max_people = data.get("maxPeople")
    if (
        not isinstance(max_people, int)
        or isinstance(max_people, bool)
        or not 1 <= max_people <= rules.qr_max_people
    ):
        return error_response(
            400,
            f"Un QR sirve para entre 1 y {rules.qr_max_people} personas. "
            f"Para más personas crea otro QR.",
        )
    # La app manda «visitors» (nombre y documento de cada persona, los dos revisados); «visitorNames»
    # (solo nombres) se sigue aceptando para los clientes anteriores.
    visitors = (
        visit_service.clean_qr_visitors(data["visitors"], max_people)
        if data.get("visitors") is not None
        else [{"name": name, "document": None} for name in visit_service.clean_visitor_names(data.get("visitorNames"), max_people)]
    )
    qr_pass = VisitQrPass(
        resident_id=owner.id,
        created_by_admin_id=g.current_user.id if by_admin else None,
        token=secrets.token_urlsafe(32),
        valid_from=valid_from.isoformat(),
        valid_until=valid_until.isoformat(),
        max_people=max_people,
        label=_qr_label(data.get("label")),
    )
    qr_pass.visitors = visitors
    vehicle = visit_service.clean_qr_vehicle(data.get("vehicle"))
    if vehicle:
        qr_pass.vehicle_type, qr_pass.vehicle_plate = vehicle["type"], vehicle["plate"]
        qr_pass.vehicle_brand, qr_pass.vehicle_color = vehicle["brand"], vehicle["color"]
    db.session.add(qr_pass)
    db.session.flush()
    if by_admin:
        add_audit_log("VISIT_QR_PASS", qr_pass.id, "created_by_administration", {"residentId": owner.id})
        notify_user(
            owner.id,
            "La administración creó un QR de visitas por ti",
            f"Del {qr_pass.valid_from} al {qr_pass.valid_until}, para {qr_pass.max_people} "
            f"{'persona' if qr_pass.max_people == 1 else 'personas'}. Lo encuentras en tus códigos QR.",
            "visit",
        )
    db.session.commit()
    result = qr_pass.to_dict(include_token=not by_admin)
    if not by_admin:
        result["qrData"] = f"DOMUX:{qr_pass.token}"
    return jsonify({"qrPass": result}), 201


@bp.get("/visits/qr-passes")
@token_required
@role_required("RESIDENT")
def get_visit_qr_passes():
    if g.current_user.role != "RESIDENT":
        return error_response(403, "Solo un residente puede consultar sus códigos QR.")
    # Por defecto salen los QR a la vista; con ?archived=true, los que el residente guardó aparte.
    archived = request.args.get("archived", "false").lower() == "true"
    passes = VisitQrPass.query.filter_by(resident_id=g.current_user.id, archived=archived).order_by(
        VisitQrPass.created_at.desc()
    ).all()
    results = []
    for qr_pass in passes:
        result = qr_pass.to_dict(include_token=True)
        result["qrData"] = f"DOMUX:{qr_pass.token}"
        results.append(result)
    return jsonify({"qrPasses": results})


@bp.put("/visits/qr-passes/<int:pass_id>/revoke")
@token_required
@role_required("RESIDENT")
def revoke_visit_qr_pass(pass_id):
    if g.current_user.role != "RESIDENT":
        return error_response(403, "Solo un residente puede revocar sus códigos QR.")
    qr_pass = db.session.get(VisitQrPass, pass_id)
    if qr_pass is None:
        return error_response(404, "Código QR no encontrado.")
    if qr_pass.resident_id != g.current_user.id:
        return error_response(403, "Solo puedes revocar tus propios códigos QR.")
    qr_pass.revoked = True
    qr_pass.revoked_at = utc_now()
    db.session.commit()
    return jsonify({"message": "Código QR revocado."})


def _qr_label(value):
    """El nombre que el residente le pone a su QR: texto corto o vacío (sin nombre)."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ApiError("El nombre del QR debe ser texto.")
    label = " ".join(value.split())
    if len(label) > 60:
        raise ApiError("El nombre del QR puede tener hasta 60 caracteres.")
    return label or None


def _own_qr_pass(pass_id):
    """El QR del residente que consulta; si no existe o es de otro, el error listo para devolver."""
    qr_pass = db.session.get(VisitQrPass, pass_id)
    if qr_pass is None:
        return None, error_response(404, "Código QR no encontrado.")
    if qr_pass.resident_id != g.current_user.id:
        return None, error_response(403, "Solo puedes cambiar tus propios códigos QR.")
    return qr_pass, None


@bp.put("/visits/qr-passes/<int:pass_id>/label")
@token_required
@role_required("RESIDENT")
def rename_visit_qr_pass(pass_id):
    """Le pone (o le quita) el nombre a un QR propio para reconocerlo en la lista."""
    data, failure = json_body()
    if failure:
        return failure
    qr_pass, failure = _own_qr_pass(pass_id)
    if failure:
        return failure
    qr_pass.label = _qr_label(data.get("label"))
    db.session.commit()
    result = qr_pass.to_dict(include_token=True)
    result["qrData"] = f"DOMUX:{qr_pass.token}"
    return jsonify({"message": "Nombre guardado.", "qrPass": result})


@bp.put("/visits/qr-passes/<int:pass_id>/archive")
@token_required
@role_required("RESIDENT")
def archive_visit_qr_pass(pass_id):
    """Guarda aparte un QR que ya no sirve (vencido o revocado), o lo vuelve a poner en la lista."""
    data, failure = json_body()
    if failure:
        return failure
    archived = data.get("archived", True)
    if not isinstance(archived, bool):
        return error_response(400, "archived debe ser verdadero o falso.")
    qr_pass, failure = _own_qr_pass(pass_id)
    if failure:
        return failure
    if archived and qr_pass.status() in ("vigente", "por_empezar"):
        return error_response(400, "Solo puedes archivar un QR vencido o revocado. Revócalo primero si ya no lo quieres.")
    qr_pass.archived = archived
    db.session.commit()
    return jsonify({"message": "QR archivado." if archived else "QR sacado del archivo.", "qrPass": qr_pass.to_dict()})


@bp.put("/visits/qr-passes/<int:pass_id>/reactivate")
@token_required
@role_required("RESIDENT")
def reactivate_visit_qr_pass(pass_id):
    """Vuelve a dejar vigente un QR revocado o vencido, sin crear otro.

    Un QR revocado vuelve a servir. Uno vencido necesita fechas nuevas (``validFrom`` y ``validUntil``);
    si no se mandan, empieza hoy con la misma duración que tenía. Las personas ya anotadas se conservan.
    """
    data, failure = json_body()
    if failure:
        return failure
    qr_pass, failure = _own_qr_pass(pass_id)
    if failure:
        return failure
    state = qr_pass.status()
    if state in ("vigente", "por_empezar"):
        return error_response(400, "Este QR ya está vigente.")
    today = colombia_today()
    rules = current_rules()
    if state == "vencido":
        try:
            if data.get("validUntil"):
                valid_until = date.fromisoformat(data["validUntil"])
                valid_from = date.fromisoformat(data["validFrom"]) if data.get("validFrom") else today
            else:
                length = (date.fromisoformat(qr_pass.valid_until) - date.fromisoformat(qr_pass.valid_from)).days
                valid_from = today
                valid_until = today + timedelta(days=length)
        except (TypeError, ValueError):
            return error_response(400, "Indica fechas válidas para el QR.")
        if valid_from < today or valid_until < valid_from:
            return error_response(400, "El período del QR debe ser actual o futuro.")
        if (valid_until - valid_from).days >= rules.qr_max_valid_days:
            return error_response(400, f"El QR puede tener una duración máxima de {rules.qr_max_valid_days} días.")
        qr_pass.valid_from, qr_pass.valid_until = valid_from.isoformat(), valid_until.isoformat()
    qr_pass.revoked = False
    qr_pass.revoked_at = None
    qr_pass.archived = False
    db.session.commit()
    result = qr_pass.to_dict(include_token=True)
    result["qrData"] = f"DOMUX:{qr_pass.token}"
    return jsonify({"message": "QR reactivado.", "qrPass": result})


def _qr_pass_for_guard(token):
    qr_pass = VisitQrPass.query.filter_by(token=token).first()
    # El QR de un residente desactivado tampoco sirve, aunque no esté anulado (TT-027).
    if qr_pass is None or qr_pass.revoked or not qr_pass.resident.is_active:
        return None, error_response(404, "Código QR inválido o revocado.")
    today = colombia_today().isoformat()
    if not qr_pass.valid_from <= today <= qr_pass.valid_until:
        return None, error_response(400, "El código QR está fuera de su período de vigencia.")
    return qr_pass, None


@bp.get("/visits/qr/<string:token>")
@token_required
@role_required("GUARD")
def inspect_visit_qr(token):
    qr_pass = VisitQrPass.query.filter_by(token=token).first()
    if qr_pass is None:
        return error_response(404, "Código QR no encontrado.")
    today = colombia_today().isoformat()
    return jsonify({
        "qrPass": qr_pass.to_dict(),
        "pendingVisitorNames": visit_service.pending_visitor_names(qr_pass),
        "pendingVisitors": [
            item for item in qr_pass.visitors if item["name"] in visit_service.pending_visitor_names(qr_pass)
        ],
        "residentName": qr_pass.resident.full_name,
        "apartment": qr_pass.resident.apartment,
        "canRegister": (
            not qr_pass.revoked
            and qr_pass.resident.is_active
            and qr_pass.valid_from <= today <= qr_pass.valid_until
        ),
        "inside": [visit.to_dict() for visit in qr_pass.visits if visit.entered_at and not visit.exited_at],
        "registeredVisits": [visit.to_dict() for visit in qr_pass.visits],
        "linkableVisits": [
            visit.to_dict()
            for visit in Visit.query.filter_by(resident_id=qr_pass.resident_id)
            .filter(
                Visit.qr_pass_id.is_(None),
                Visit.approval_status != "rechazada",
            ).all()
            if visit.entered_at is None or visit.exited_at is not None
        ],
    })


@bp.post("/visits/qr/<string:token>/entry")
@token_required
@role_required("GUARD")
def enter_visit_qr(token):
    data, failure = json_body()
    if failure:
        return failure
    stay = visit_service.expected_stay(data.get("expectedStayMinutes"))
    qr_pass, failure = _qr_pass_for_guard(token)
    if failure:
        return failure
    visit_id = data.get("visitId")
    if visit_id is not None and (not isinstance(visit_id, int) or isinstance(visit_id, bool)):
        return error_response(400, "El visitante seleccionado no es válido.")
    visit = db.session.get(Visit, visit_id) if visit_id is not None else None
    if visit_id is not None and (
        visit is None
        or visit.resident_id != qr_pass.resident_id
        or visit.qr_pass_id not in (None, qr_pass.id)
        or visit.approval_status == "rechazada"
        # Una visita de un apartamento anterior de ese residente no se une a un QR de su apartamento de hoy.
        or (visit.apartment_id is not None and visit.apartment_id != (
            qr_pass.resident.apartment_id if qr_pass.resident else None
        ))
    ):
        return error_response(400, "El registro no puede vincularse a este código QR.")
    visitor_name = data.get("visitorName")
    if visit is None:
        if not isinstance(visitor_name, str) or not visitor_name.strip():
            return error_response(400, "Escribe el nombre del visitante.")
        visitor_name = visitor_name.strip()
    elif visitor_name is not None and (
        not isinstance(visitor_name, str)
        or visitor_name.strip().casefold() != visit.visitor_name.casefold()
    ):
        return error_response(400, "El nombre no coincide con el visitante seleccionado.")
    if visit and visit.entered_at and not visit.exited_at:
        return error_response(409, "Este visitante ya aparece dentro.")
    if visit is not None and visit.qr_pass_id == qr_pass.id:
        if len(qr_pass.visits) > qr_pass.max_people:
            return error_response(409, "El QR alcanzó el límite de personas. Debe generarse otro código.")
    else:
        if len(qr_pass.visits) >= qr_pass.max_people:
            return error_response(409, "El QR alcanzó el límite de personas. Debe generarse otro código.")
    if visit is None:
        # Si el residente anotó el documento de esta persona en el QR, queda en la visita.
        listed_document = qr_pass.document_of(visitor_name)
        visit = Visit(
            resident_id=qr_pass.resident_id,
            registered_by=g.current_user.id,
            visitor_name=visitor_name,
            visitor_document=listed_document,
            media_consent=bool(listed_document),
            type="visitante",
            approval_status="aprobada",
            authorization_method="qr",
            qr_pass=qr_pass,
        )
        db.session.add(visit)
        db.session.flush()
    elif visit.qr_pass_id is None:
        visit.qr_pass = qr_pass
        if visit.approval_status == "pendiente":
            visit.approval_status = "aprobada"
            visit.events.append(VisitEvent(
                event_type="aprobada",
                method="qr",
                actor_id=g.current_user.id,
            ))
    visit.authorization_method = "qr"
    visit.entered_at = utc_now()
    visit.exited_at = None
    visit.exit_returning = False
    _start_stay(visit, stay)
    visit.events.append(VisitEvent(
        event_type="entrada",
        method="qr",
        actor_id=g.current_user.id,
    ))
    notify_user(
        qr_pass.resident_id,
        "Entró una visita con tu QR",
        f"{visit.visitor_name} ingresó a la unidad con tu QR"
        + (f" «{qr_pass.label}»." if qr_pass.label else "."),
        "visit",
    )
    db.session.commit()
    return jsonify({"message": "Entrada por QR registrada.", "visit": visit.to_dict()}), 201


@bp.post("/visits/qr/<string:token>/exit")
@token_required
@role_required("GUARD")
def exit_visit_qr(token):
    data, failure = json_body()
    if failure:
        return failure
    visit_id = data.get("visitId")
    returning = data.get("returningToday", False)
    if not isinstance(visit_id, int) or isinstance(visit_id, bool):
        return error_response(400, "Selecciona un visitante.")
    if not isinstance(returning, bool):
        return error_response(400, "returningToday debe ser verdadero o falso.")
    qr_pass = VisitQrPass.query.filter_by(token=token).first()
    if qr_pass is None:
        return error_response(404, "Código QR no encontrado.")
    visit = db.session.get(Visit, visit_id)
    if visit is None or visit.qr_pass_id != qr_pass.id:
        return error_response(404, "El visitante no pertenece a este código QR.")
    if visit.entered_at is None or visit.exited_at is not None:
        return error_response(400, "El visitante no figura actualmente dentro.")
    visit.exited_at = utc_now()
    visit.exit_returning = returning
    visit.events.append(VisitEvent(
        event_type="salida",
        method="qr",
        actor_id=g.current_user.id,
        returning_today=returning,
    ))
    notify_user(
        qr_pass.resident_id,
        "Salió una visita de tu QR",
        f"{visit.visitor_name} salió de la unidad"
        + (" y vuelve hoy." if returning else " y no vuelve con este QR."),
        "visit",
    )
    db.session.commit()
    return jsonify({"message": "Salida por QR registrada.", "visit": visit.to_dict()})


@bp.get("/notifications")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def get_notifications():
    # Las alertas pendientes (tiempo máximo de parqueo, visitas largas) se generan
    # al consultar: no hay un reloj que las dispare (ver services/alert_service.py).
    run_alerts()
    notifications = Notification.query.filter_by(
        user_id=g.current_user.id
    ).order_by(Notification.created_at.desc()).all()
    return jsonify({"notifications": [item.to_dict() for item in notifications]})


@bp.put("/notifications/<int:notification_id>/read")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def mark_notification_read(notification_id):
    notification = db.session.get(Notification, notification_id)
    if notification is None:
        return error_response(404, "Notificación no encontrada")
    if notification.user_id != g.current_user.id:
        return error_response(403, "No puedes modificar una notificación ajena")
    notification.is_read = True
    db.session.commit()
    return jsonify({"message": "Notificación marcada como leída", "notification": notification.to_dict()})


@bp.put("/notifications/read-all")
@token_required
@role_required("ADMIN", "GUARD", "RESIDENT")
def mark_all_notifications_read():
    """Marca como leídas todas las notificaciones de quien consulta, en una sola instrucción."""
    updated = Notification.query.filter_by(user_id=g.current_user.id, is_read=False).update(
        {"is_read": True}, synchronize_session=False
    )
    db.session.commit()
    return jsonify({
        "message": "Notificaciones marcadas como leídas" if updated else "No tenías notificaciones sin leer",
        "updatedCount": updated,
    })
