"""Franjas, cruces y límites de las reservas de zonas comunes (HU-050 a HU-055, RN-019 a RN-022).

Las reglas de cada zona (horario, aforo, anticipación y plazos) están guardadas en la
zona; aquí solo se aplican.
"""

import calendar
from collections import defaultdict
from datetime import date, timedelta

from extensions import db
from models import Reservation, ReservationWaitlist
from services.notification_service import notify_user
from services.zone_rules import is_maintenance_day, slots_overlap

#: Las que ya quedaron confirmadas (la administración las aprobó).
ACTIVE_RESERVATION_STATUSES = ("activa", "aprobada")

#: Las que ocupan la franja para los demás residentes: desde que se pide, la franja queda apartada;
#: si la administración la rechaza o se cancela, se libera sola (RN-019).
SLOT_HOLDING_RESERVATION_STATUSES = ("pendiente", "activa", "aprobada")

#: Las que cuentan para los límites diario y semanal del residente.
LIMIT_RESERVATION_STATUSES = ("pendiente", "activa", "aprobada")

#: Las que esperan la decisión de la administración: solo esas se aprueban o se rechazan.
PENDING_RESERVATION_STATUSES = ("pendiente", "activa")

#: Las que la administración todavía puede cancelar.
CANCELLABLE_RESERVATION_STATUSES = ("pendiente", "activa", "aprobada")

#: Las que ya terminaron: no admiten más mensajes en la conversación.
CLOSED_RESERVATION_STATUSES = ("rechazada", "cancelada")


def reservation_conflicts(common_area_id, day, time_slot, exclude_id=None, include_pending=True):
    """True si la franja se cruza con otra reserva de la zona que la tiene apartada (RN-019).

    Por defecto también cuentan las pendientes: quien pide primero aparta la franja. Con
    ``include_pending=False`` solo cuentan las ya aprobadas (lo usa la administración al decidir).
    Se compara por horas, no por el texto: aunque la zona cambie de horario, dos
    franjas que se pisan siguen contando como cruce.
    """
    statuses = SLOT_HOLDING_RESERVATION_STATUSES if include_pending else ACTIVE_RESERVATION_STATUSES
    query = Reservation.query.with_entities(Reservation.time_slot).filter(
        Reservation.common_area_id == common_area_id,
        Reservation.date == day,
        Reservation.status.in_(statuses),
    )
    if exclude_id is not None:
        query = query.filter(Reservation.id != exclude_id)
    return any(slots_overlap(time_slot, taken) for (taken,) in query.all())


def _taken_slots(common_area_id, day):
    return [
        slot
        for (slot,) in Reservation.query.with_entities(Reservation.time_slot).filter(
            Reservation.common_area_id == common_area_id,
            Reservation.date == day,
            Reservation.status.in_(SLOT_HOLDING_RESERVATION_STATUSES),
        ).all()
    ]


def reservation_availability(area, day):
    """Franjas libres y ocupadas de la zona ese día (ISO AAAA-MM-DD).

    Si la zona está cerrada por mantenimiento (RN-021) o la administración la cerró, no ofrece ninguna
    franja. En el segundo caso ``zoneClosedReason`` trae el motivo que escribió la administración.
    """
    if area.is_closed:
        return {
            "availableSlots": [], "occupiedSlots": [], "closed": True, "zoneClosedReason": area.closed_reason,
        }
    if is_maintenance_day(area.maintenance_weekday, date.fromisoformat(day)):
        return {"availableSlots": [], "occupiedSlots": [], "closed": True, "zoneClosedReason": None}
    taken = _taken_slots(area.id, day)
    occupied = [slot for slot in area.slots if any(slots_overlap(slot, other) for other in taken)]
    return {
        "availableSlots": [slot for slot in area.slots if slot not in occupied],
        "occupiedSlots": occupied,
        "closed": False,
        "zoneClosedReason": None,
    }


def month_calendar(area, year, month):
    """Días del mes que no se pueden reservar: los llenos y los cerrados (RN-020 y RN-021).

    Un día está lleno cuando ya no queda ninguna franja libre; mientras quede una,
    el calendario solo bloquea las horas ocupadas. Devuelve (llenos, cerrados) como
    listas de fechas ISO ordenadas.
    """
    prefix = f"{year:04d}-{month:02d}-"
    taken_by_day = defaultdict(list)
    for day, slot in Reservation.query.with_entities(Reservation.date, Reservation.time_slot).filter(
        Reservation.common_area_id == area.id,
        Reservation.date.like(f"{prefix}%"),
        Reservation.status.in_(SLOT_HOLDING_RESERVATION_STATUSES),
    ).all():
        taken_by_day[day].append(slot)
    slots = area.slots
    full = sorted(
        day
        for day, taken in taken_by_day.items()
        if slots and all(any(slots_overlap(slot, other) for other in taken) for slot in slots)
    )
    closed = [
        date(year, month, number).isoformat()
        for number in range(1, calendar.monthrange(year, month)[1] + 1)
        if is_maintenance_day(area.maintenance_weekday, date(year, month, number))
    ]
    return full, closed


def weekly_reservation_count(resident_id, common_area_id, day):
    """Reservas del residente en esa zona, en la semana (de lunes a domingo) de ``day``."""
    week_start = day - timedelta(days=day.weekday())
    week_end = week_start + timedelta(days=6)
    return Reservation.query.filter(
        Reservation.resident_id == resident_id,
        Reservation.common_area_id == common_area_id,
        Reservation.date.between(week_start.isoformat(), week_end.isoformat()),
        Reservation.status.in_(LIMIT_RESERVATION_STATUSES),
        Reservation.is_archived.is_(False),
    ).count()


def waitlist_entry_taken(resident_id, common_area_id, day, time_slot):
    """True si el residente ya está en la lista de espera de ese horario."""
    return ReservationWaitlist.query.filter_by(
        resident_id=resident_id, common_area_id=common_area_id, date=day, time_slot=time_slot
    ).first() is not None


def notify_waitlist(reservation):
    """Avisa a quienes esperaban el horario que una reserva cancelada o rechazada dejó libre.

    Se avisa solo a quienes esperaban un horario que se cruza con el liberado y que ahora de verdad está
    libre (si otra reserva lo sigue ocupando, nadie se entera). El lugar en la lista se borra al avisar.
    No hace commit. Devuelve cuántos residentes avisó.
    """
    waiting = ReservationWaitlist.query.filter_by(
        common_area_id=reservation.common_area_id, date=reservation.date
    ).order_by(ReservationWaitlist.id).all()
    sent = 0
    zone = reservation.common_area.name if reservation.common_area else "la zona común"
    for entry in waiting:
        if not slots_overlap(entry.time_slot, reservation.time_slot):
            continue
        if reservation_conflicts(entry.common_area_id, entry.date, entry.time_slot, exclude_id=reservation.id):
            continue
        notify_user(
            entry.resident_id,
            "Se liberó un horario que esperabas",
            f"{zone} ya está libre el {entry.date} de {entry.time_slot}. Resérvala pronto: "
            "el primero que la pida se la queda.",
            "reservation",
        )
        db.session.delete(entry)
        sent += 1
    return sent


def reservations_of_day(day):
    """Las reservas confirmadas de un día (ISO AAAA-MM-DD), ordenadas por zona y hora, para portería y administración."""
    return (
        Reservation.query.filter(
            Reservation.date == day,
            Reservation.status.in_(ACTIVE_RESERVATION_STATUSES),
            Reservation.is_archived.is_(False),
        )
        .order_by(Reservation.time_slot, Reservation.id)
        .all()
    )
