"""Documentación interactiva de la API (Swagger): la página donde se ven y se prueban todas las rutas.

Son dos direcciones públicas y de solo lectura, fuera de ``/api`` a propósito (no son rutas del contrato):

- ``/docs``: la página de Swagger UI, que lee el contrato y dibuja cada ruta con un botón «Try it out».
- ``/docs/openapi.yaml``: el contrato (``docs/api/openapi.yaml``). El servidor se despliega solo con la carpeta
  ``backend``, así que lleva su propia copia en ``backend/openapi``; una prueba (``test_api_docs.py``) comprueba
  que las dos copias sean idénticas, y ``scripts/sync_openapi.py`` la actualiza.

Al servirlo, se le agrega «este servidor» como primer servidor (ver ``THIS_SERVER``). El contrato no trae datos de nadie. Para probar rutas protegidas se entra con ``POST /api/auth/login`` y se
pega el token en el botón «Authorize».
"""

from pathlib import Path

from flask import Blueprint, Response

bp = Blueprint("docs", __name__)

SPEC_PATH = Path(__file__).resolve().parent.parent / "openapi" / "openapi.yaml"

SWAGGER_UI_VERSION = "5.17.14"

#: Huellas (SRI) de los dos archivos de Swagger UI de esa versión: si la red de distribución entregara otro
#: archivo, el navegador no lo ejecuta. Si se cambia la versión, hay que calcularlas de nuevo
#: (``openssl dgst -sha384 -binary archivo | openssl base64 -A``).
CSS_HASH = "sha384-wxLW6kwyHktdDGr6Pv1zgm/VGJh99lfUbzSn6HNHBENZlCN7W602k9VkGdxuFvPn"
JS_HASH = "sha384-wmyclcVGX/WhUkdkATwhaK1X1JtiNrr2EoYJ+diV3vj4v6OC5yCeSu+yW13SYJep"

#: Política de seguridad de /docs. Esta página está en el mismo origen que la web de administración: sin
#: esta política, un script ajeno que corriera aquí podría usar la sesión abierta del administrador.
#: Solo deja correr scripts del propio servidor y del archivo fijado de Swagger UI.
CSP = (
    "default-src 'none'; "
    "script-src 'self' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "img-src 'self' data: https:; "
    "font-src 'self' data: https://cdn.jsdelivr.net; "
    "connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

INIT_JS = """window.onload = function () {
  window.ui = SwaggerUIBundle({
    url: "/docs/openapi.yaml",
    dom_id: "#swagger-ui",
    deepLinking: true,
    // El token que se pega en «Authorize» no se guarda en el navegador: al cerrar la página se pierde.
    persistAuthorization: false,
    tryItOutEnabled: true
  });
};
"""

PAGE = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>API de DOMUX · Documentación</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@{version}/swagger-ui.css"
        integrity="{css_hash}" crossorigin="anonymous">
  <style>body {{ margin: 0; }}</style>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@{version}/swagger-ui-bundle.js"
          integrity="{js_hash}" crossorigin="anonymous"></script>
  <script src="/docs/init.js"></script>
</body>
</html>
"""


def _headers(response):
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/docs")
def swagger_page():
    """La página de Swagger UI."""
    page = PAGE.format(version=SWAGGER_UI_VERSION, css_hash=CSS_HASH, js_hash=JS_HASH)
    return _headers(Response(page, mimetype="text/html"))


@bp.get("/docs/init.js")
def swagger_init():
    """El arranque de Swagger UI, en un archivo aparte para que la política de seguridad no permita scripts dentro de la página."""
    return _headers(Response(INIT_JS, mimetype="text/javascript"))


#: Primer servidor que se le agrega al contrato al servirlo: una dirección relativa («/»), que Swagger UI resuelve
#: con el servidor desde el que se abrió la página. Así «Try it out» prueba el mismo servidor (Render, local...)
#: sin que el contrato oficial tenga que nombrar ninguna dirección real.
THIS_SERVER = "servers:\n- url: /\n  description: Este servidor (el que estás usando)\n"


def contract_for_this_server():
    """El contrato oficial con «este servidor» como primera opción de la lista de servidores."""
    text = SPEC_PATH.read_text(encoding="utf-8")
    return text.replace("servers:\n", THIS_SERVER, 1)


@bp.get("/docs/openapi.yaml")
def openapi_spec():
    """El contrato de la API en YAML."""
    return Response(contract_for_this_server(), mimetype="application/yaml")
