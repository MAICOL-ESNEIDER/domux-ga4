"""Portería vehicular: vehículos de visitantes con parqueadero y vehículos de residentes.

Aquí están las reglas de HU-035 a HU-041 (RN-013, RN-014 y RN-015); las rutas
solo leen la solicitud y responden. Nada se borra: cada entrada y cada
movimiento quedan como historial (ADR-013).

Todas las funciones lanzan ApiError con un mensaje claro cuando algo no es
válido o choca con otra cosa. Ninguna hace commit: lo hace la ruta, para que
todo lo que cambió se guarde junto o no se guarde nada.

Dos guardias pueden registrar vehículos al mismo tiempo, así que ocupar y
liberar un parqueadero se hace con una sola instrucción UPDATE que pregunta y
cambia a la vez («pásalo a ocupado solo si seguía libre»). Así la base de datos
deja pasar a uno solo y el otro recibe un parqueadero distinto (RN-013).
"""

from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from errors import ApiError
from extensions import db
from models import (
    MOVEMENT_TYPES,
    ParkingSpot,
    User,
    Vehicle,
    VehicleMovement,
    Visit,
    VisitorVehicleEntry,
)
from services.unit_rules import current_rules
from time_utils import format_colombia, utc_now
from validators import normalize_plate, validate_colombian_plate

#: Cuántos vehículos de residentes devuelve la búsqueda por placa.
RESIDENT_SEARCH_LIMIT = 20

#: Mínimo de caracteres para buscar una placa: con menos saldrían casi todos los vehículos.
MIN_PLATE_SEARCH = 2


# ---------------------------------------------------------------------------
# Lectura de datos
# ---------------------------------------------------------------------------

def clean_plate(value):
    """Lee una placa de la solicitud: sin espacios ni guiones, en mayúsculas y colombiana."""
    if value is None:
        raise ApiError("La placa es obligatoria.")
    if (error := validate_colombian_plate(value)) is not None:
        raise ApiError(error)
    return normalize_plate(value)


def _whole_id(value, label):
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ApiError(f"El campo '{label}' debe ser un número entero positivo.")
    return value


def _flag(value, label):
    if value is None:
        return False
    if not isinstance(value, bool):
        raise ApiError(f"El campo '{label}' debe ser verdadero o falso.")
    return value


# ---------------------------------------------------------------------------
# Parqueaderos de visitantes (HU-037)
# ---------------------------------------------------------------------------

def visitor_spots_query():
    """Los parqueaderos de visitantes vigentes, en orden de código."""
    return ParkingSpot.query.filter(
        ParkingSpot.kind == "visitante", ParkingSpot.retired_at.is_(None)
    ).order_by(ParkingSpot.code)


def free_visitor_spots(excluding_id=None):
    """Los parqueaderos de visitantes libres para un carro; el primero es el que se sugiere.

    No cuenta los marcados «para motos»: esos se llenan con motos (ver ``_assign_moto_spot``).
    """
    query = visitor_spots_query().filter(ParkingSpot.occupied.is_(False), ParkingSpot.for_motos.is_(False))
    if excluding_id is not None:
        query = query.filter(ParkingSpot.id != excluding_id)
    return query.all()


def _set_occupied(spot_id, occupied):
    """Cambia el parqueadero a ocupado (o libre) solo si estaba en el estado contrario.

    Devuelve True si el cambio lo hizo esta solicitud. Es una sola instrucción
    UPDATE: si dos guardias eligen el mismo parqueadero a la vez, la base deja
    pasar a uno solo y al otro le devuelve False (RN-013).
    """
    result = db.session.execute(
        update(ParkingSpot)
        .where(
            ParkingSpot.id == spot_id,
            ParkingSpot.occupied.is_(not occupied),
            ParkingSpot.retired_at.is_(None),
        )
        .values(occupied=occupied)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def _no_free_spots_error():
    return ApiError(
        "No hay parqueaderos de visitantes libres. Puedes registrar la entrada sin parqueadero.",
        409,
        noFreeSpots=True,
        suggestedSpot=None,
    )


def _spot_taken_error(spot):
    """El parqueadero elegido ya estaba ocupado: se rechaza y se sugiere otro libre (HU-039)."""
    others = free_visitor_spots(excluding_id=spot.id)
    if not others:
        return ApiError(
            f"El parqueadero {spot.code} ya está ocupado y no hay otros de visitantes libres. "
            "Puedes registrar la entrada sin parqueadero.",
            409,
            noFreeSpots=True,
            suggestedSpot=None,
        )
    return ApiError(
        f"El parqueadero {spot.code} ya está ocupado. Te sugerimos el {others[0].code}.",
        409,
        noFreeSpots=False,
        suggestedSpot=others[0].to_dict(),
    )


def visitor_board(now=None):
    """La vista de ocupación de los parqueaderos de visitantes (HU-037).

    Trae cada parqueadero con la entrada que lo ocupa (placa, apartamento y tiempo),
    cuántos hay libres y ocupados, el que se sugiere y los vehículos que están
    adentro sin parqueadero.
    """
    now = now or utc_now()
    spots = visitor_spots_query().all()
    inside = VisitorVehicleEntry.query.filter(VisitorVehicleEntry.exited_at.is_(None)).all()
    by_spot = {entry.spot_id: entry for entry in inside if entry.spot_id is not None}
    items = []
    capacity = current_rules().motos_per_car_spot
    for spot in spots:
        item = spot.to_dict()
        entry = by_spot.get(spot.id)
        item["entry"] = entry.to_dict(now) if entry else None
        if spot.for_motos:
            item["motosInside"] = motos_in(spot.id)
            item["motosCapacity"] = capacity
        items.append(item)
    free = [spot for spot in spots if not spot.occupied and not spot.for_motos]
    return {
        "spots": items,
        "total": len(spots),
        "free": len(free),
        "occupied": len(spots) - len(free),
        "suggestedSpotId": free[0].id if free else None,
        "withoutSpot": [entry.to_dict(now) for entry in inside if entry.spot_id is None],
        "overdue": sum(1 for entry in inside if entry.is_overdue(now)),
        "maxDays": current_rules().visitor_parking_max_days,
    }


# ---------------------------------------------------------------------------
# Entrada y salida de vehículos visitantes (HU-035, HU-036, HU-038 y HU-039)
# ---------------------------------------------------------------------------

def _visit_for_entry(visit_id):
    """La visita a la que pertenece el vehículo: debe estar autorizada y no haber salido (RN-010)."""
    visit = db.session.get(Visit, _whole_id(visit_id, "visitId"))
    if visit is None:
        raise ApiError("La visita no existe.", 404)
    if visit.approval_status != "aprobada":
        raise ApiError(
            "La visita no está autorizada: el residente, una llamada o un QR vigente "
            "deben autorizarla antes de registrar el vehículo.",
            409,
        )
    if visit.exited_at is not None:
        raise ApiError(
            "Esta visita ya registró su salida: registra de nuevo su entrada "
            "antes de ingresar el vehículo.",
            409,
        )
    return visit


def _chosen_spot(spot_id):
    spot = db.session.get(ParkingSpot, _whole_id(spot_id, "spotId"))
    if spot is None or spot.is_retired:
        raise ApiError("El parqueadero no existe o ya fue retirado.", 404)
    if spot.kind != "visitante":
        raise ApiError(f"El parqueadero {spot.code} no es de visitantes.")
    return spot


VEHICLE_TYPES = ("carro", "moto")


def _vehicle_type(value):
    if value in (None, ""):
        return "carro"
    if value not in VEHICLE_TYPES:
        raise ApiError("El tipo de vehículo debe ser «carro» o «moto».")
    return value


def motos_in(spot_id):
    """Cuántas motos hay adentro en un parqueadero compartido."""
    return VisitorVehicleEntry.query.filter(
        VisitorVehicleEntry.shared_spot_id == spot_id, VisitorVehicleEntry.exited_at.is_(None)
    ).count()


def _assign_moto_spot(data):
    """Busca lugar para una moto en un parqueadero «para motos» con cupo (regla «motos por cupo de carro»).

    Devuelve el parqueadero o None si no hay ninguno con cupo (entonces la moto usa un parqueadero normal).
    Cuando la moto completa el cupo, el parqueadero queda ocupado.
    """
    capacity = current_rules().motos_per_car_spot
    spot_id = data.get("spotId")
    candidates = visitor_spots_query().filter(ParkingSpot.for_motos.is_(True), ParkingSpot.occupied.is_(False))
    if spot_id is not None:
        candidates = candidates.filter(ParkingSpot.id == _whole_id(spot_id, "spotId"))
    for spot in candidates.all():
        inside = motos_in(spot.id)
        if inside < capacity:
            if inside + 1 >= capacity:
                _set_occupied(spot.id, True)
                db.session.expire(spot)
            return spot
    return None


def _assign_spot(data):
    """Ocupa el parqueadero que corresponde y lo devuelve; None si se registra sin parqueadero.

    Con spotId se usa ese; si ya estaba ocupado se rechaza y se sugiere otro libre.
    Sin spotId se toma el primero libre. Con withoutSpot el vehículo entra sin
    parqueadero, algo que el guardia decide cuando no queda ninguno libre.
    """
    without_spot = _flag(data.get("withoutSpot"), "withoutSpot")
    spot_id = data.get("spotId")
    if without_spot and spot_id is not None:
        raise ApiError("Indica un parqueadero o que el vehículo entra sin parqueadero, no las dos cosas.")
    if without_spot:
        return None
    if spot_id is not None:
        spot = _chosen_spot(spot_id)
        if not _set_occupied(spot.id, True):
            raise _spot_taken_error(spot)
        db.session.expire(spot)
        return spot
    for spot in free_visitor_spots():
        if _set_occupied(spot.id, True):
            db.session.expire(spot)
            return spot
    raise _no_free_spots_error()


def register_visitor_entry(data, guard):
    """Registra la entrada de un vehículo visitante y le asigna parqueadero (HU-035 y HU-036).

    El vehículo pertenece a una visita autorizada (RN-010). Antes de guardar se
    comprueba que el parqueadero siga libre y que la placa no esté ya adentro
    (RN-013); si dos guardias chocan, los índices únicos de la base lo impiden.
    """
    plate = clean_plate(data.get("plate"))
    visit = _visit_for_entry(data.get("visitId"))
    open_entry = VisitorVehicleEntry.query.filter_by(plate=plate, exited_at=None).first()
    if open_entry is not None:
        where = f" en el parqueadero {open_entry.spot.code}" if open_entry.spot else ""
        raise ApiError(f"El vehículo {plate} ya figura adentro{where}.", 409)
    vehicle_type = _vehicle_type(data.get("vehicleType"))
    shared = None
    chosen = data.get("spotId")
    chosen_spot = db.session.get(ParkingSpot, chosen) if isinstance(chosen, int) and not isinstance(chosen, bool) else None
    if chosen_spot is not None and chosen_spot.for_motos and vehicle_type != "moto":
        raise ApiError(f"El parqueadero {chosen_spot.code} es para motos: elige otro para el carro.")
    if vehicle_type == "moto" and not _flag(data.get("withoutSpot"), "withoutSpot"):
        shared = _assign_moto_spot(data)
        if shared is None and chosen_spot is not None and chosen_spot.for_motos:
            raise ApiError(f"El parqueadero {chosen_spot.code} ya tiene todas las motos que caben.", 409)
    spot = None if shared is not None else _assign_spot(data)
    entry = VisitorVehicleEntry(
        plate=plate,
        visit_id=visit.id,
        # El apartamento que la visita guardó, no el actual de quien la autorizó (puede haberse mudado).
        apartment_id=visit.apartment_id or (visit.resident.apartment_id if visit.resident else None),
        spot_id=spot.id if spot else None,
        shared_spot_id=shared.id if shared else None,
        vehicle_type=vehicle_type,
        entered_at=utc_now(),
        registered_by=guard.id,
    )
    db.session.add(entry)
    try:
        db.session.flush()
    except IntegrityError as error:
        # Otra solicitud ganó la carrera justo antes: se deshace todo y se explica.
        db.session.rollback()
        raise _entry_conflict(plate, spot) from error
    return entry


def _entry_conflict(plate, spot):
    if VisitorVehicleEntry.query.filter_by(plate=plate, exited_at=None).first() is not None:
        return ApiError(f"El vehículo {plate} ya figura adentro.", 409)
    if spot is not None:
        spot = db.session.get(ParkingSpot, spot.id)
        return _spot_taken_error(spot)
    return ApiError("No se pudo registrar la entrada: inténtalo de nuevo.", 409)


def register_visitor_exit(entry, guard):
    """Registra la salida de un vehículo visitante y deja libre su parqueadero (HU-038, RN-014).

    La salida se marca solo si la entrada seguía abierta: si otro guardia la
    cerró un instante antes, no se libera dos veces un parqueadero que ya
    pudo asignarse a otro vehículo.
    """
    result = db.session.execute(
        update(VisitorVehicleEntry)
        .where(VisitorVehicleEntry.id == entry.id, VisitorVehicleEntry.exited_at.is_(None))
        .values(exited_at=utc_now(), exited_by_id=guard.id)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise ApiError("Este vehículo ya registró su salida.", 409)
    if entry.spot_id is not None:
        _set_occupied(entry.spot_id, False)
    if entry.shared_spot_id is not None:
        # Salió una moto: en el parqueadero compartido vuelve a haber cupo.
        _set_occupied(entry.shared_spot_id, False)
    db.session.expire(entry)
    return entry


def entries_query(inside=None, overdue=None, plate=None, apartment_id=None, now=None):
    """Historial de entradas de vehículos visitantes, de la más reciente a la más antigua (HU-041)."""
    query = VisitorVehicleEntry.query
    if inside is True:
        query = query.filter(VisitorVehicleEntry.exited_at.is_(None))
    elif inside is False:
        query = query.filter(VisitorVehicleEntry.exited_at.isnot(None))
    if overdue:
        cutoff = (now or utc_now()) - _max_stay()
        query = query.filter(
            VisitorVehicleEntry.exited_at.is_(None), VisitorVehicleEntry.entered_at <= cutoff
        )
    if plate:
        query = query.filter(VisitorVehicleEntry.plate.contains(normalize_plate(plate), autoescape=True))
    if apartment_id is not None:
        query = query.filter(VisitorVehicleEntry.apartment_id == apartment_id)
    return query.order_by(VisitorVehicleEntry.entered_at.desc(), VisitorVehicleEntry.id.desc())


def entry_counts(plate=None, apartment_id=None, now=None):
    """Cuántas entradas hay en cada situación entre las de esa placa y ese apartamento (HU-088).

    Son los números de la consulta de la web: los que siguen adentro, los que ya pasaron el tiempo
    máximo, los que ya salieron y el total. Los vencidos también cuentan entre los que están adentro.
    """
    def count(**filters):
        return entries_query(plate=plate, apartment_id=apartment_id, now=now, **filters).order_by(None).count()

    return {
        "inside": count(inside=True),
        "overdue": count(overdue=True),
        "exited": count(inside=False),
        "all": count(),
    }


def _max_stay():
    """Cuánto puede quedarse un vehículo visitante: 3 días o el plazo que fijó la unidad (RN-015)."""
    return timedelta(days=current_rules().visitor_parking_max_days)


# ---------------------------------------------------------------------------
# Vehículos de residentes (HU-040)
# ---------------------------------------------------------------------------

def _last_movements(vehicle_ids):
    """El último movimiento de cada vehículo: {id del vehículo: movimiento}."""
    if not vehicle_ids:
        return {}
    latest = (
        db.session.query(
            VehicleMovement.vehicle_id, db.func.max(VehicleMovement.id).label("last_id")
        )
        .filter(VehicleMovement.vehicle_id.in_(vehicle_ids))
        .group_by(VehicleMovement.vehicle_id)
        .subquery()
    )
    rows = VehicleMovement.query.join(latest, VehicleMovement.id == latest.c.last_id).all()
    return {movement.vehicle_id: movement for movement in rows}


def resident_vehicle_dict(vehicle, last_movement):
    """El vehículo con su apartamento y si está adentro, según su último movimiento."""
    unit = vehicle.unit
    return {
        **vehicle.to_dict(),
        "apartmentId": unit.apartment_id,
        "apartment": unit.apartment,
        "isInside": last_movement is not None and last_movement.movement_type == "entrada",
        "lastMovementType": last_movement.movement_type if last_movement else None,
        "lastMovementAt": last_movement.to_dict()["createdAt"] if last_movement else None,
    }


def known_visitor_plate(plate_text):
    """Lo que se sabe de una placa de visitante que ya entró antes: tipo de vehículo, a quién visitó y cuántas veces.

    Sirve para llenar solo el formulario de entrada con los vehículos que vuelven seguido. Devuelve None si la
    placa nunca había entrado o no es una placa completa.
    """
    plate = normalize_plate(plate_text) if isinstance(plate_text, str) else ""
    if len(plate) < 5:
        return None
    last = (
        VisitorVehicleEntry.query.filter_by(plate=plate).order_by(VisitorVehicleEntry.id.desc()).first()
    )
    if last is None:
        return None
    visit = last.visit
    return {
        "plate": plate,
        "vehicleType": last.vehicle_type,
        "visitorName": visit.visitor_name if visit is not None else None,
        "residentName": visit.resident.full_name if visit is not None and visit.resident is not None else None,
        "apartment": last.apartment.label if last.apartment else None,
        "times": VisitorVehicleEntry.query.filter_by(plate=plate).count(),
        "lastEnteredAt": format_colombia(last.entered_at),
    }


def resident_vehicle_counts():
    """Cuántos vehículos de residentes hay en total, adentro y afuera (por su último movimiento)."""
    ids = [row[0] for row in db.session.query(Vehicle.id).filter(Vehicle.retired_at.is_(None)).all()]
    last = _last_movements(ids)
    inside = sum(1 for vehicle_id in ids if last.get(vehicle_id) is not None and last[vehicle_id].movement_type == "entrada")
    return {"total": len(ids), "inside": inside, "outside": len(ids) - inside}


def search_resident_vehicles(text):
    """Busca vehículos vigentes de residentes por una parte de la placa (HU-040)."""
    plate_text = normalize_plate(text) if isinstance(text, str) else ""
    if len(plate_text) < MIN_PLATE_SEARCH:
        raise ApiError(f"Escribe al menos {MIN_PLATE_SEARCH} caracteres de la placa.")
    vehicles = (
        Vehicle.query.filter(Vehicle.retired_at.is_(None))
        .filter(Vehicle.plate.contains(plate_text, autoescape=True))
        .order_by(Vehicle.plate)
        .limit(RESIDENT_SEARCH_LIMIT)
        .all()
    )
    last = _last_movements([vehicle.id for vehicle in vehicles])
    return [resident_vehicle_dict(vehicle, last.get(vehicle.id)) for vehicle in vehicles]


def resident_drivers(unit):
    """Los residentes del apartamento del vehículo que pueden conducirlo: las cuentas de residente activas."""
    if unit is None or unit.apartment_id is None:
        return []
    residents = (
        User.query.filter_by(role="RESIDENT", is_active=True, apartment_id=unit.apartment_id)
        .order_by(User.name, User.last_name, User.id)
        .all()
    )
    return [{"id": resident.id, "name": resident.full_name} for resident in residents]


def _driver_of(vehicle, driver_id):
    """El residente que conduce, que debe ser del apartamento del vehículo; None si no se indicó."""
    if driver_id is None:
        return None
    if not isinstance(driver_id, int) or isinstance(driver_id, bool):
        raise ApiError("El conductor debe ser un residente válido.")
    allowed = {item["id"]: item for item in resident_drivers(vehicle.unit)}
    if driver_id not in allowed:
        raise ApiError("El conductor debe ser un residente del apartamento al que pertenece el vehículo.")
    return allowed[driver_id]


def register_resident_movement(plate_text, movement_type, guard, driver_id=None):
    """Registra la entrada o la salida de un vehículo de residente con la hora del servidor.

    Devuelve (vehículo, movimiento, aviso). Si el movimiento repite el anterior
    (dos entradas seguidas, por ejemplo) se guarda igual, para no frenar la
    portería, y el aviso se lo cuenta al guardia. ``driver_id`` es el residente
    del apartamento que lo conduce en ese momento (opcional).
    """
    plate = clean_plate(plate_text)
    if movement_type not in MOVEMENT_TYPES:
        raise ApiError("El tipo de movimiento debe ser 'entrada' o 'salida'.")
    vehicle = Vehicle.query.filter_by(plate=plate, retired_at=None).first()
    if vehicle is None:
        raise ApiError(f"No hay un vehículo de residente con la placa {plate}.", 404)
    driver = _driver_of(vehicle, driver_id)
    previous = _last_movements([vehicle.id]).get(vehicle.id)
    warning = None
    if previous is not None and previous.movement_type == movement_type:
        warning = f"El vehículo ya tenía registrada una {movement_type}; se guardó de todas formas."
    elif previous is None and movement_type == "salida":
        warning = "El vehículo no tenía una entrada registrada; se guardó la salida de todas formas."
    movement = VehicleMovement(
        vehicle_id=vehicle.id, plate=plate, movement_type=movement_type, registered_by=guard.id,
        driver_id=driver["id"] if driver else None,
        driver_name=driver["name"] if driver else None,
    )
    db.session.add(movement)
    db.session.flush()
    return vehicle, movement, warning


# ---------------------------------------------------------------------------
# Buscar una placa en «Registrar entrada» y registrar visitantes que llegan en vehículo
# ---------------------------------------------------------------------------

#: Largo de una placa colombiana completa (ABC123 o ABC12D): con menos la app no busca.
PLATE_LENGTH = 6

#: Cuánto tiempo sigue «esperando» un visitante registrado con su vehículo antes de dejar de mostrarse.
ARRIVAL_WINDOW = timedelta(hours=24)

#: Máximo de personas que se registran de una vez en el mismo vehículo.
MAX_PEOPLE_PER_VEHICLE = 8


def _waiting_visits(plate, now):
    """Las visitas registradas con este vehículo que todavía no lo han hecho entrar."""
    with_entry = db.session.query(VisitorVehicleEntry.visit_id).filter(VisitorVehicleEntry.plate == plate)
    return (
        Visit.query.filter(
            Visit.vehicle_plate == plate,
            Visit.exited_at.is_(None),
            Visit.approval_status != "rechazada",
            Visit.created_at >= now - ARRIVAL_WINDOW,
            Visit.id.notin_(with_entry),
        )
        .order_by(Visit.id)
        .all()
    )


def _waiting_visit_dict(visit):
    return {
        "id": visit.id,
        "visitorName": visit.visitor_name,
        "approvalStatus": visit.approval_status,
        "residentName": visit.resident.full_name if visit.resident else None,
        "apartment": visit.apartment,
        "residentPhone": visit.resident.phone or None if visit.resident else None,
        "vehicleType": visit.vehicle_type,
        "vehicleSpotId": visit.vehicle_spot_id,
        "vehicleWithoutSpot": bool(visit.vehicle_without_spot),
    }


def lookup_plate(plate_text):
    """Qué es una placa para el guardia: de un residente, de un visitante que ya está adentro o esperando, o nueva.

    ``kind`` dice cuál es el caso: «incompleta» (aún no tiene el largo de una placa), «residente» (trae el
    vehículo y los residentes del apartamento que pueden conducirlo), «visitante_adentro» (trae la entrada
    abierta, para registrar su salida), «visitante_esperando» (trae las personas ya registradas con ese
    vehículo y su estado de autorización) o «nueva» (no está en ninguna parte: se registra al visitante).
    """
    plate = normalize_plate(plate_text) if isinstance(plate_text, str) else ""
    result = {"plate": plate, "kind": "incompleta", "vehicle": None, "drivers": [], "entry": None,
              "visitors": [], "known": None}
    if len(plate) < PLATE_LENGTH:
        return result
    if validate_colombian_plate(plate) is not None:
        raise ApiError("La placa debe tener formato colombiano, por ejemplo ABC123 o ABC12D.")
    vehicle = Vehicle.query.filter_by(plate=plate, retired_at=None).first()
    if vehicle is not None:
        last = _last_movements([vehicle.id]).get(vehicle.id)
        result.update(kind="residente", vehicle=resident_vehicle_dict(vehicle, last),
                      drivers=resident_drivers(vehicle.unit))
        return result
    open_entry = VisitorVehicleEntry.query.filter_by(plate=plate, exited_at=None).first()
    if open_entry is not None:
        result.update(kind="visitante_adentro", entry=open_entry.to_dict(), known=known_visitor_plate(plate))
        return result
    waiting = _waiting_visits(plate, utc_now())
    result["known"] = known_visitor_plate(plate)
    if waiting:
        result.update(kind="visitante_esperando", visitors=[_waiting_visit_dict(visit) for visit in waiting])
    else:
        result["kind"] = "nueva"
    return result


def arrival_vehicle(data):
    """Valida el vehículo de un grupo de visitantes y devuelve lo que se anota en cada visita.

    El vehículo entra de verdad cuando una de las visitas se autoriza (RN-010): aquí solo se guardan la placa,
    el tipo y el parqueadero (o «sin parqueadero») que eligió el guardia, iguales para todas las personas.
    """
    plate = clean_plate(data.get("plate"))
    if Vehicle.query.filter_by(plate=plate, retired_at=None).first() is not None:
        raise ApiError(f"La placa {plate} es de un vehículo de residente: se registra su entrada, no como visitante.", 409)
    if VisitorVehicleEntry.query.filter_by(plate=plate, exited_at=None).first() is not None:
        raise ApiError(f"El vehículo {plate} ya figura adentro.", 409)
    if _waiting_visits(plate, utc_now()):
        raise ApiError(f"El vehículo {plate} ya tiene visitantes registrados esperando.", 409)
    vehicle_type = _vehicle_type(data.get("vehicleType"))
    without_spot = _flag(data.get("withoutSpot"), "withoutSpot")
    spot_id = data.get("spotId")
    if without_spot and spot_id is not None:
        raise ApiError("Indica un parqueadero o que el vehículo entra sin parqueadero, no las dos cosas.")
    if spot_id is not None:
        spot = _chosen_spot(spot_id)
        if spot.for_motos and vehicle_type != "moto":
            raise ApiError(f"El parqueadero {spot.code} es para motos: elige otro para el carro.")
    return {
        "vehicle_plate": plate,
        "vehicle_type": vehicle_type,
        "vehicle_spot_id": spot_id,
        "vehicle_without_spot": without_spot,
    }
