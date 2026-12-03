"""«Informes» en la web: los números de paquetes, visitas, vehículos y reservas, solo para leer.

Los números salen de ``GET /api/admin/reports/overview``; aquí solo se dibujan, cada uno con un enlace a
la lista que lo explica (donde también están los filtros y la descarga a Excel).
"""

from flask import flash, g, render_template

from web import bp
from web.api import Api
from web.security import login_required


@bp.get("/informes")
@login_required
def reports_page():
    result = Api(g.web_user).get("/api/admin/reports/overview")
    if not result.ok:
        flash(result.error, "error")
    return render_template(
        "web/reports.html",
        loaded=result.ok,
        packages=result.get("packages", {}),
        visits=result.get("visits", {}),
        vehicles=result.get("vehicles", {}),
        reservations=result.get("reservations", {}),
    )
