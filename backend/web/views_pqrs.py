"""PQRS en la web (HU-078): la bandeja con la solicitud abierta al lado (DEC-097 y UI-103).

Son las mismas reglas de la app (RN-024: no se cambia el estado sin escribir una respuesta; la
respuesta por lotes solo sirve para PQRS del mismo tipo): la web reúne lo que escribió la
administración y lo manda a la API. En la pantalla ancha la bandeja y la solicitud se ven juntas; en
la angosta (celular o ventana pequeña) son dos pantallas, con un enlace para volver.

Las fotos, videos y audios de las PQRS no viajan dentro de la página: cada uno se pide aparte a una
ruta que solo entrega imágenes, videos y audios, con una política de seguridad que no deja ejecutar
nada (ver ``file_response``).
"""

from flask import abort, flash, g, redirect, render_template, request, url_for

from extensions import db
from models import Pqrs, PqrsMessage
from services import pqrs_service
from services.audit_service import add_audit_log
from services.unit_rules import PQRS_CATEGORIES
from web import bp
from web.api import Api
from web.exports import PQRS_COLUMNS, excel_download, filters_text
from web.forms import compact, number, text
from web.security import login_required
from web.support import fetch_all, file_response, wants_download
from web.texts import PQRS_STATUSES, plural
from web.uploads import attach_media

#: Filas de la bandeja por página.
PAGE_SIZE = 15

#: Los tipos de PQRS que ofrece la app (PqrsScreen.kt); son los mismos a los que se les fija un plazo.
CATEGORIES = PQRS_CATEGORIES

STATUS_OPTIONS = tuple((key, label) for key, (label, _tone) in PQRS_STATUSES.items())

#: Del color más urgente al menos urgente, con las palabras del semáforo de la app.
DEADLINE_OPTIONS = (("rojo", "Vencida"), ("amarillo", "Por vencer"), ("verde", "En plazo"))

#: La API solo deja responder por lotes con estos dos estados.
BATCH_STATUS_OPTIONS = tuple(option for option in STATUS_OPTIONS if option[0] != "abierta")


# --- Lo que se pide en la URL -------------------------------------------------------------------

def _filters():
    """Los filtros de la bandeja; un valor desconocido se ignora."""
    state = request.args.get("estado", "")
    category = request.args.get("tipo", "")
    deadline = request.args.get("plazo", "")
    return {
        "q": (request.args.get("q") or "").strip(),
        "estado": state if state in dict(STATUS_OPTIONS) else "",
        "tipo": category if category in CATEGORIES else "",
        "plazo": deadline if deadline in dict(DEADLINE_OPTIONS) else "",
        "archivadas": "1" if request.args.get("archivadas") == "1" else "",
    }


def _api_filters(filters):
    """Los filtros de la bandeja como se los pide la API (sin la página)."""
    return {
        "view": "summary", "status": filters["estado"], "category": filters["tipo"],
        "semaphore": filters["plazo"], "search": filters["q"],
        "includeArchived": "true" if filters["archivadas"] else "",
    }


def _list_args():
    """Lo que hay que conservar en los enlaces y formularios para volver a la misma bandeja."""
    args = {key: value for key, value in _filters().items() if value}
    page = request.args.get("page", type=int)
    if page and page > 1:
        args["page"] = page
    return args


# --- La bandeja y la solicitud -------------------------------------------------------------------

def _thread(pqrs):
    """La conversación sin su primer mensaje cuando este solo repite la solicitud (que ya se muestra arriba)."""
    messages = list(pqrs.get("messages") or [])
    if messages:
        first = messages[0]
        same_text = (first.get("message") or "") == (pqrs.get("message") or "")
        if same_text and (pqrs.get("hasMedia") or not first.get("hasMedia")):
            messages = messages[1:]
    return messages


def _default_reply(pqrs):
    """Una PQRS abierta se contesta, casi siempre, pasándola a «en proceso»; las demás conservan su estado."""
    status = pqrs.get("status") if pqrs else "en_proceso"
    return {"status": "en_proceso" if status == "abierta" else status, "adminResponse": ""}


def _inbox(selected_id=None, reply=None, batch=None, status=200):
    """La bandeja con los filtros de la URL y, si se pide, la solicitud abierta al lado."""
    api = Api(g.web_user)
    filters = _filters()
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    result = api.get("/api/pqrs", **_api_filters(filters), page=page, pageSize=PAGE_SIZE)
    if not result.ok:
        flash(result.error, "error")
    total_pages = result.get("totalPages", 1) or 1
    if request.method == "GET" and result.ok and not result.get("pqrs") and page > 1:
        # Un enlace viejo a una página que ya no existe lleva a la última.
        return redirect(url_for(request.endpoint, **{**(request.view_args or {}), **_list_args(), "page": total_pages}))

    selected = None
    if selected_id is not None:
        found = api.get(f"/api/pqrs/{selected_id}", view="summary")
        if found.status == 404:
            abort(404)
        if found.ok:
            selected = found.get("pqrs")
        else:
            flash(found.error, "error")

    return render_template(
        "web/pqrs.html",
        items=result.get("pqrs", []), total=result.get("total", 0), page=page, pages=total_pages,
        filters=filters, list_args=_list_args(),
        excel_url=url_for("web.pqrs_excel", **{key: value for key, value in filters.items() if value}),
        selected=selected, thread=_thread(selected) if selected else [],
        reply=reply or _default_reply(selected),
        batch=batch or {"ids": [], "status": "en_proceso", "message": "", "open": False},
        status_options=STATUS_OPTIONS, deadline_options=DEADLINE_OPTIONS, category_options=CATEGORIES,
        status_reply_options=STATUS_OPTIONS, status_batch_options=BATCH_STATUS_OPTIONS,
    ), status


@bp.get("/pqrs")
@login_required
def pqrs_list():
    return _inbox()


@bp.get("/pqrs/<int:pqrs_id>")
@login_required
def pqrs_detail(pqrs_id):
    return _inbox(pqrs_id)


@bp.get("/pqrs/excel")
@login_required
def pqrs_excel():
    """La bandeja, con los filtros que tenga, en Excel (sin conversaciones ni adjuntos)."""
    filters = _filters()
    words = filters_text((
        ("Búsqueda", filters["q"]),
        ("Estado", dict(STATUS_OPTIONS).get(filters["estado"])),
        ("Tipo", filters["tipo"]),
        ("Plazo", dict(DEADLINE_OPTIONS).get(filters["plazo"])),
        ("Incluye archivadas", "Sí" if filters["archivadas"] else ""),
    ))
    back = url_for("web.pqrs_list", **{key: value for key, value in filters.items() if value})
    return excel_download(
        "pqrs", "PQRS", Api(g.web_user), "/api/pqrs", "pqrs", _api_filters(filters), words, PQRS_COLUMNS, back
    )


# --- Responder -------------------------------------------------------------------------------------

@bp.route("/pqrs/<int:pqrs_id>/responder", methods=("GET", "POST"))
@login_required
def pqrs_respond(pqrs_id):
    """Cambia el estado y manda la respuesta al residente, con las reglas de la app (RN-024)."""
    if request.method == "GET":
        # Un enlace a esta dirección (por ejemplo, el de otra página de la bandeja tras un error) vuelve a la solicitud.
        return redirect(url_for("web.pqrs_detail", pqrs_id=pqrs_id, **_list_args()))
    reply = {"status": text("status"), "adminResponse": text("adminResponse")}
    body = compact(reply)
    # La respuesta puede llevar una foto, un video, un audio o un PDF, como en la app.
    if problem := attach_media(body, request.files.get("media")):
        flash(problem, "error")
        return _inbox(pqrs_id, reply=reply, status=400)
    result = Api(g.web_user).put(f"/api/pqrs/{pqrs_id}/respond", body)
    if result.ok:
        flash("PQRS actualizada.", "success")
        return redirect(url_for("web.pqrs_detail", pqrs_id=pqrs_id, **_list_args()))
    flash(result.error, "error")
    return _inbox(pqrs_id, reply=reply, status=result.status)


@bp.route("/pqrs/lote", methods=("GET", "POST"))
@login_required
def pqrs_batch():
    """Una misma respuesta para varias PQRS marcadas en la bandeja (deben ser del mismo tipo)."""
    if request.method == "GET":
        return redirect(url_for("web.pqrs_list", **_list_args()))
    # Lo que no es un número se manda tal cual: la API lo rechaza con su mensaje.
    ids = [int(value) if value.isascii() and value.isdigit() else value for value in request.form.getlist("ids")]
    chosen = {"ids": ids, "status": text("batchStatus") or "en_proceso", "message": text("batchMessage"), "open": True}
    body = compact({"pqrsIds": ids, "status": text("batchStatus"), "message": chosen["message"]})
    result = Api(g.web_user).post("/api/pqrs/batch/respond", body)
    if result.ok:
        flash(f"{plural(result.get('updatedCount', len(ids)), 'PQRS actualizada', 'PQRS actualizadas')}.", "success")
        return redirect(url_for("web.pqrs_list", **_list_args()))
    flash(result.error, "error")
    return _inbox(batch=chosen, status=result.status)


# --- Registrar a nombre de un residente --------------------------------------------------------------

def _new_page(api, values, status=200):
    residents, failure = fetch_all(api, "/api/admin/users", "users", role="RESIDENT", isActive="true")
    if failure is not None:
        flash(failure.error, "error")
    options = [
        (item["id"], f"{item['fullName']} · {item['apartment']}" if item.get("apartment") else item["fullName"])
        for item in residents
    ]
    return render_template(
        "web/pqrs_new.html", values=values, resident_options=options,
        category_pairs=[(name, name) for name in CATEGORIES],
    ), status


@bp.route("/pqrs/nueva", methods=("GET", "POST"))
@login_required
def pqrs_new():
    """Registra una PQRS a nombre de un residente; la app le avisa y queda anotado que la registró la administración."""
    api = Api(g.web_user)
    if request.method == "POST":
        values = {key: text(key) for key in ("residentId", "category", "subject", "message", "incidentDate", "incidentTime")}
        body = compact({
            "residentId": number("residentId"), "category": values["category"],
            "subject": values["subject"], "message": values["message"],
            "incidentDate": values["incidentDate"], "incidentTime": values["incidentTime"],
        })
        if problem := attach_media(body, request.files.get("media")):
            flash(problem, "error")
            return _new_page(api, values, 400)
        result = api.post("/api/pqrs", body)
        if result.ok:
            flash("PQRS registrada a nombre del residente. Se le avisó en la app.", "success")
            created = result.get("pqrs", {}).get("id")
            return redirect(url_for("web.pqrs_detail", pqrs_id=created) if created else url_for("web.pqrs_list"))
        flash(result.error, "error")
        return _new_page(api, values, result.status)
    return _new_page(api, {
        # «Ayudar a un residente» abre este formulario con el residente ya elegido.
        "residentId": request.args.get("residente", type=int) or "", "category": CATEGORIES[0], "subject": "", "message": "", "incidentDate": "", "incidentTime": "",
    })


# --- Adjuntos ------------------------------------------------------------------------------------------

@bp.get("/pqrs/<int:pqrs_id>/adjunto")
@login_required
def pqrs_attachment(pqrs_id):
    """El adjunto con el que el residente radicó la PQRS; se descarga solo si quien lo subió lo permitió."""
    allowed = bool(db.session.query(Pqrs.media_downloadable).filter(Pqrs.id == pqrs_id).scalar())
    _note_download(pqrs_id, allowed)
    return file_response(pqrs_service.attachment(pqrs_id), allowed)


@bp.get("/pqrs/<int:pqrs_id>/mensajes/<int:message_id>/adjunto")
@login_required
def pqrs_message_attachment(pqrs_id, message_id):
    """El adjunto de un mensaje; los que subió la administración siempre los puede descargar."""
    row = (
        db.session.query(PqrsMessage.media_downloadable, PqrsMessage.author_role)
        .filter(PqrsMessage.pqrs_id == pqrs_id, PqrsMessage.id == message_id)
        .first()
    )
    allowed = row is not None and (bool(row.media_downloadable) or row.author_role == "ADMIN")
    _note_download(pqrs_id, allowed)
    return file_response(pqrs_service.attachment(pqrs_id, message_id), allowed)


def _note_download(pqrs_id, allowed):
    """Deja en la auditoría que la administración descargó un adjunto."""
    if allowed and wants_download():
        add_audit_log("pqrs", pqrs_id, "attachment_downloaded", None, actor=g.web_user)
        db.session.commit()
