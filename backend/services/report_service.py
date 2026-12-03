"""Los números de la página «Informes» de la administración (solo lectura).

Junta en un solo lugar cuántos paquetes, visitas, vehículos y reservas hay y en qué estado, con los
mismos contadores que ya usan la portería y el resumen del inicio. No guarda nada.
"""

from datetime import timedelta

from models import PackageItem, Reservation, Visit
from services.summary_service import _unclaimed_packages, visits_awaiting_admin
from services.unit_rules import current_rules
from services.vehicle_service import entries_query, resident_vehicle_counts
from time_utils import colombia_day_to_utc, colombia_today


def _package_counts():
    rules = current_rules()
    over_orange, over_red = _unclaimed_packages(rules)
    base = PackageItem.query.filter(PackageItem.is_deleted.is_(False))
    return {
        "waiting": base.filter(PackageItem.status == "pendiente").count(),
        "delivered": base.filter(PackageItem.status == "entregado").count(),
        "orangeHours": rules.package_orange_hours,
        "redHours": rules.package_red_hours,
        "overOrange": over_orange,
        "overRed": over_red,
        "total": base.count(),
    }


def _visit_counts():
    start = colombia_day_to_utc(colombia_today())
    end = start + timedelta(days=1)
    return {
        "inside": Visit.query.filter(Visit.entered_at.isnot(None), Visit.exited_at.is_(None)).count(),
        "enteredToday": Visit.query.filter(Visit.entered_at >= start, Visit.entered_at < end).count(),
        "pendingApproval": Visit.query.filter(Visit.approval_status == "pendiente").count(),
        "awaitingAdmin": visits_awaiting_admin(),
        "total": Visit.query.count(),
    }


def _vehicle_counts():
    residents = resident_vehicle_counts()
    return {
        "visitorsInside": entries_query(inside=True).count(),
        "visitorsOverdue": entries_query(overdue=True).count(),
        "residentsInside": residents["inside"],
        "residentsTotal": residents["total"],
    }


def _reservation_counts():
    today = colombia_today().isoformat()
    live = Reservation.query.filter(Reservation.is_archived.is_(False))
    return {
        "toApprove": live.filter(Reservation.status.in_(("pendiente", "activa"))).count(),
        "upcomingApproved": live.filter(
            Reservation.status.in_(("aprobada", "activa")), Reservation.date >= today
        ).count(),
        "today": live.filter(Reservation.status.in_(("aprobada", "activa")), Reservation.date == today).count(),
        "total": live.count(),
    }


def overview():
    """Los contadores de paquetes, visitas, vehículos y reservas, para la página de informes."""
    return {
        "packages": _package_counts(),
        "visits": _visit_counts(),
        "vehicles": _vehicle_counts(),
        "reservations": _reservation_counts(),
    }
