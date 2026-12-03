"""«Ayudar a un residente» en la web: la administración hace algo a nombre de un residente que no pudo hacerlo solo.

Se elige al residente y, desde la misma página, se le reserva una zona, se le crea una PQRS (abre el formulario
de PQRS con el residente ya elegido) o se le crea un QR de visitas. Todo pasa por la misma API de la app: queda
anotado que lo hizo la administración («atención asistida») y el residente recibe un aviso. El motivo de la ayuda
no se guarda en ninguna parte.
"""

from flask import flash, g, redirect, render_template, request, url_for

from web import bp
from web.api import Api
from web.forms import compact, number, text
from web.security import login_required
from web.support import fetch_all, flash_result

#: Cuántas personas se pueden escribir en un QR desde esta página (el servidor aplica el límite de la unidad).
QR_ROWS = 5


def _clean_document(value):
    """El documento sin espacios, puntos ni guiones y en mayúscula, como lo deja la app."""
    return "".join(ch for ch in value if not ch.isspace() and ch not in ".-").upper()


def _residents(api):
    residents, failure = fetch_all(api, "/api/admin/users", "users", role="RESIDENT", isActive="true")
    if failure is not None:
        flash(failure.error, "error")
    return residents


def _page(values=None, status=200):
    api = Api(g.web_user)
    residents = _residents(api)
    options = [
        (item["id"], f"{item['fullName']} · {item['apartment']}" if item.get("apartment") else item["fullName"])
        for item in residents
    ]
    chosen_id = request.args.get("residente", type=int)
    resident = next((item for item in residents if item["id"] == chosen_id), None)
    zones, area, day, availability = [], request.args.get("zona", type=int), request.args.get("fecha", "").strip(), None
    if resident is not None:
        zones_result = api.get("/api/common-areas")
        zones = [item for item in zones_result.get("areas", []) if item.get("isOpen", True)]
        if area and day:
            availability = api.get("/api/reservations/availability", commonAreaId=area, date=day)
            if not availability.ok:
                flash(availability.error, "error")
                availability = None
    slot_options = []
    if availability is not None and not availability.get("closed"):
        slots = list(availability.get("availableSlots", []))
        if availability.get("allowFullDay") and availability.get("fullDaySlot"):
            slots.append(availability["fullDaySlot"])
        slot_options = [(slot, slot) for slot in slots]
    return render_template(
        "web/assist.html",
        resident_options=options, resident=resident, zones=zones,
        zone_options=[(item["id"], item["name"]) for item in zones],
        area=area, day=day, availability=availability.data if availability else None, slot_options=slot_options,
        qr_rows=range(1, QR_ROWS + 1), values=values or {},
    ), status


@bp.get("/ayudar")
@login_required
def assist_page():
    return _page()


@bp.post("/ayudar/reserva")
@login_required
def assist_reservation():
    """Reserva una zona a nombre del residente (queda pendiente de aprobar, como cualquier reserva)."""
    resident_id = number("residentId")
    body = compact({
        "residentId": resident_id, "commonAreaId": number("commonAreaId"),
        "date": text("date"), "timeSlot": text("timeSlot"), "attendees": number("attendees"),
    })
    result = Api(g.web_user).post("/api/reservations", body)
    if result.ok:
        flash("Reserva registrada a nombre del residente. Se le avisó en la app.", "success")
    else:
        flash(result.error, "error")
    return redirect(url_for("web.assist_page", residente=resident_id if isinstance(resident_id, int) else None))


@bp.post("/ayudar/qr")
@login_required
def assist_qr():
    """Crea un QR de visitas a nombre del residente; no se muestra el código: lo recibe el residente en la app."""
    resident_id = number("residentId")
    visitors = []
    for index in range(1, QR_ROWS + 1):
        name, document = text(f"name_{index}"), _clean_document(text(f"document_{index}"))
        if name or document:
            visitors.append(compact({"name": name, "document": document}))
    redirect_to = redirect(url_for("web.assist_page", residente=resident_id if isinstance(resident_id, int) else None))
    if not visitors:
        flash("Escribe al menos una persona con su nombre, apellido y documento.", "error")
        return redirect_to
    body = compact({
        "residentId": resident_id, "label": text("label"), "validFrom": text("validFrom"),
        "validUntil": text("validUntil"), "maxPeople": len(visitors), "visitors": visitors,
    })
    result = Api(g.web_user).post("/api/visits/qr-passes", body)
    if result.ok:
        flash("QR de visitas creado a nombre del residente. Se le avisó en la app.", "success")
    else:
        flash(result.error, "error")
    return redirect_to
