"""Alertas que el servidor calcula al consultar, sin un proceso aparte (RN-012, RN-015 y RN-018).

Render no tiene aquí un programador de tareas que corra cada cierto tiempo, así
que las alertas se revisan cuando alguien abre las notificaciones o la vista de
portería. Cada alerta se marca en su fila al avisarla (una sola instrucción UPDATE
que pregunta y marca a la vez), de modo que nunca se avisa dos veces aunque dos
personas consulten a la vez.

Más adelante, si hay un programador, basta con llamar a run_alerts() desde él.
"""

from datetime import timedelta

from sqlalchemy import update

from extensions import db
from models import (
    PACKAGE_REMINDER_HOURS,
    PACKAGE_REMINDER_MAX,
    PackageItem,
    Reservation,
    User,
    Visit,
    VisitorVehicleEntry,
)
from services.notification_service import notify_user
from services.unit_rules import current_rules
from time_utils import to_colombia, utc_now


def _claim(model, row_id, column, moment):
    """Marca la alerta de una fila como avisada solo si nadie la había marcado.

    Devuelve True si esta llamada fue la que la marcó, y entonces debe avisar.
    """
    result = db.session.execute(
        update(model)
        .where(model.id == row_id, column.is_(None))
        .values({column.key: moment})
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


def _days_text(days):
    return f"{days} día" if days == 1 else f"{days} días"


def _stay_text(minutes):
    """Una duración en minutos como «45 minutos», «2 horas» o «1 hora y 30 minutos»."""
    hours, rest = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hora" if hours == 1 else f"{hours} horas")
    if rest:
        parts.append(f"{rest} minuto" if rest == 1 else f"{rest} minutos")
    return " y ".join(parts)


def alert_overstays(now=None):
    """Le pregunta al residente si su visitante sigue en la unidad cuando pasa la estadía prevista (RN-012, HU-031).

    Solo mira las visitas que están dentro y tienen una estadía anotada. Devuelve
    cuántas avisó. No hace commit: lo hace run_alerts.
    """
    now = now or utc_now()
    candidates = Visit.query.filter(
        Visit.entered_at.isnot(None),
        Visit.exited_at.is_(None),
        Visit.expected_stay_minutes.isnot(None),
        Visit.overstay_alerted_at.is_(None),
    ).all()
    sent = 0
    for visit in candidates:
        if not visit.is_overstay(now) or not visit.resident.is_active:
            continue
        if not _claim(Visit, visit.id, Visit.overstay_alerted_at, now):
            continue
        notify_user(
            visit.resident_id,
            "¿Tu visitante sigue en la unidad?",
            f"{visit.visitor_name} entró a las {to_colombia(visit.entered_at).strftime('%H:%M')} "
            f"y su estadía prevista de {_stay_text(visit.expected_stay_minutes)} ya terminó. "
            "Si ya salió, avisa a portería para registrar su salida.",
            "visit",
        )
        sent += 1
    return sent


def alert_overdue_vehicles(now=None):
    """Avisa a los guardias de los vehículos visitantes que pasaron el tiempo máximo (RN-015, HU-041).

    Son 3 días, o el plazo que fije la administración en las reglas de la unidad. Devuelve cuántos vehículos avisó.
    No hace commit: lo hace run_alerts.
    """
    now = now or utc_now()
    max_days = current_rules().visitor_parking_max_days
    pending = VisitorVehicleEntry.query.filter(
        VisitorVehicleEntry.exited_at.is_(None),
        VisitorVehicleEntry.overdue_alerted_at.is_(None),
        VisitorVehicleEntry.entered_at <= now - timedelta(days=max_days),
    ).all()
    if not pending:
        return 0
    guards = User.query.filter_by(role="GUARD", is_active=True).all()
    if not guards:
        return 0
    sent = 0
    for entry in pending:
        if not _claim(VisitorVehicleEntry, entry.id, VisitorVehicleEntry.overdue_alerted_at, now):
            continue
        days = entry.parked_minutes(now) // (24 * 60)
        spot = f" en el parqueadero {entry.place.code}" if entry.place else ""
        apartment = entry.apartment.label if entry.apartment else "un apartamento sin identificar"
        for guard in guards:
            notify_user(
                guard.id,
                "Vehículo visitante pasó el tiempo máximo",
                f"El vehículo {entry.plate}, que visita {apartment}, lleva {_days_text(days)}"
                f"{spot}. El máximo es {_days_text(max_days)}.",
                "vehicle",
            )
        # Al residente al que visita también se le avisa, para que su visitante lo saque a tiempo.
        host_id = entry.visit.resident_id if entry.visit is not None else None
        if host_id is not None:
            notify_user(
                host_id,
                "El vehículo de tu visita pasó el tiempo máximo",
                f"El vehículo {entry.plate} de tu visita lleva {_days_text(days)} en la unidad{spot}. "
                f"El máximo es {_days_text(max_days)}: pídele que lo retire.",
                "vehicle",
            )
        sent += 1
    return sent


def _wait_text(hours):
    """Cuánto lleva esperando un paquete: «8 horas», «1 día» o «2 días y 4 horas»."""
    days, rest = divmod(hours, 24)
    parts = []
    if days:
        parts.append(f"{days} día" if days == 1 else f"{days} días")
    if rest or not days:
        parts.append(f"{rest} hora" if rest == 1 else f"{rest} horas")
    return " y ".join(parts)


def alert_package_reminders(now=None):
    """Le recuerda al dueño que su paquete sigue en portería: cada 8 horas durante 3 días (9 avisos).

    Se cuenta desde que llegó a la portería (cuando se le avisó por primera vez) y se detiene solo cuando
    el paquete se entrega, se archiva o ya se mandaron los 9. Si nadie abrió la app durante un rato, se manda
    un solo aviso al volver, no varios juntos. Después del último, la portería lo ve en rojo y se le sugiere
    llamar al residente. Devuelve cuántos avisos mandó. No hace commit: lo hace run_alerts.
    """
    now = now or utc_now()
    step = timedelta(hours=PACKAGE_REMINDER_HOURS)
    candidates = PackageItem.query.filter(
        PackageItem.status == "pendiente",
        PackageItem.is_deleted.is_(False),
        PackageItem.for_unit.is_(False),
        PackageItem.arrived_at.isnot(None),
        PackageItem.arrived_at <= now - step,
        PackageItem.reminders_sent < PACKAGE_REMINDER_MAX,
    ).all()
    sent = 0
    for package in candidates:
        due = min(PACKAGE_REMINDER_MAX, int((now - package.arrived_at) / step))
        done = package.reminders_sent or 0
        if due <= done or not package.resident or not package.resident.is_active:
            continue
        # Se marca con una sola instrucción que pregunta y marca a la vez: dos consultas a la vez no avisan doble.
        claimed = db.session.execute(
            update(PackageItem)
            .where(PackageItem.id == package.id, PackageItem.reminders_sent == done, PackageItem.status == "pendiente")
            .values(reminders_sent=due, last_reminder_at=now)
            .execution_options(synchronize_session=False)
        )
        if claimed.rowcount != 1:
            continue
        hours = int((now - package.arrived_at).total_seconds() // 3600)
        last = (
            " Es el último recordatorio: si no puedes pasar, la portería te va a llamar."
            if due == PACKAGE_REMINDER_MAX else ""
        )
        notify_user(
            package.resident_id,
            "Tu paquete sigue en portería",
            f"Tu paquete ({package.description or 'sin descripción'}) lleva {_wait_text(hours)} esperándote. "
            f"Pasa a recogerlo.{last}",
            "package",
        )
        sent += 1
    return sent


#: Cuántas horas antes de empezar se manda el segundo recordatorio de una reserva.
RESERVATION_REMINDER_HOURS = 3


def _slot_start_minutes(time_slot):
    """Minutos desde la medianoche a los que empieza el rango «HH:MM-HH:MM»; None si no tiene ese formato."""
    try:
        hours, minutes = time_slot.split("-")[0].split(":")
        return int(hours) * 60 + int(minutes)
    except (AttributeError, ValueError):
        return None


def alert_reservation_reminders(now=None):
    """Recuerda al residente sus reservas confirmadas: el día antes y unas horas antes de empezar.

    Cada recordatorio se manda una sola vez. Devuelve cuántos mandó. No hace commit: lo hace run_alerts.
    """
    now = now or utc_now()
    local_now = to_colombia(now)
    today = local_now.date()
    tomorrow = today + timedelta(days=1)
    candidates = Reservation.query.filter(
        Reservation.date.in_((today.isoformat(), tomorrow.isoformat())),
        Reservation.status.in_(("activa", "aprobada")),
        Reservation.is_archived.is_(False),
    ).all()
    sent = 0
    for reservation in candidates:
        zone = reservation.common_area.name if reservation.common_area else "la zona común"
        if reservation.date == tomorrow.isoformat():
            if reservation.reminder_day_sent_at is None and _claim(
                Reservation, reservation.id, Reservation.reminder_day_sent_at, now
            ):
                notify_user(
                    reservation.resident_id,
                    "Mañana tienes una reserva",
                    f"Mañana tienes {zone} de {reservation.time_slot}.",
                    "reservation",
                )
                sent += 1
            continue
        start = _slot_start_minutes(reservation.time_slot)
        if start is None:
            continue
        minutes_left = start - (local_now.hour * 60 + local_now.minute)
        if 0 < minutes_left <= RESERVATION_REMINDER_HOURS * 60 and _claim(
            Reservation, reservation.id, Reservation.reminder_hours_sent_at, now
        ):
            notify_user(
                reservation.resident_id,
                "Tu reserva empieza pronto",
                f"Hoy tienes {zone} de {reservation.time_slot}.",
                "reservation",
            )
            sent += 1
    return sent


def run_alerts(now=None):
    """Revisa todas las alertas pendientes y guarda los avisos; devuelve cuántos generó."""
    now = now or utc_now()
    total = (
        alert_overdue_vehicles(now)
        + alert_overstays(now)
        + alert_package_reminders(now)
        + alert_reservation_reminders(now)
    )
    if total:
        db.session.commit()
    return total
