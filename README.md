# DOMUX — Gestión de unidades residenciales (Proyecto Final GA4 - SENA ADSO)

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-REST_API-000000?style=for-the-badge&logo=flask&logoColor=white)
![Kotlin](https://img.shields.io/badge/Kotlin-1.9.24-7F52FF?style=for-the-badge&logo=kotlin&logoColor=white)
![Jetpack Compose](https://img.shields.io/badge/Jetpack_Compose-Material_3-4285F4?style=for-the-badge&logo=jetpackcompose&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/DB-PostgreSQL-336791?style=for-the-badge&logo=postgresql&logoColor=white)

**DOMUX** es un sistema para que la administración, la portería y los residentes de una unidad residencial lleven en un solo lugar las visitas, los vehículos, los paquetes, los comunicados, las PQRS (peticiones, quejas, reclamos y sugerencias) y las reservas de zonas comunes.

Es el proyecto final (**GA4**) del programa **Tecnología en Análisis y Desarrollo de Software (ADSO)** del SENA, Centro de Tecnología de la Manufactura Avanzada (CTMA), Medellín, ficha 3223873.

**Contenido:**
[Problema y solución](#problema-y-solución) ·
[Qué incluye](#qué-incluye) ·
[Tecnologías](#tecnologías) ·
[Producción](#producción) ·
[Ejecución en local](#ejecución-en-local) ·
[Pruebas](#pruebas) ·
[Estructura](#estructura-del-repositorio) ·
[Autores](#autores) ·
[Licencia](#licencia) ·
[Más información](#más-información)

## Problema y solución

**Problema.** La unidad no tiene una herramienta digital única: la portería, los comunicados, las PQRS, las reservas y la paquetería se llevan por separado, en papel, cuadernos o chats. Por eso los registros de portería se pierden, los avisos oficiales se mezclan con otros mensajes, las PQRS no tienen seguimiento, las reservas se cruzan y no hay un registro confiable de paquetes ni de parqueaderos de visitantes.

**Solución.** DOMUX reúne esos procesos en un servidor propio, una app Android y una web de administración. No pide hardware nuevo: usa los celulares de los residentes y la tablet o el celular de la portería.

## Qué incluye

| Pieza | Qué es | Carpeta |
| :--- | :--- | :--- |
| **App Android** | La usan la administración, la portería y los residentes. Hecha en Kotlin con Jetpack Compose. | `android/` |
| **Servidor (API)** | Guarda los datos y aplica las reglas. Hecho en Python con Flask. | `backend/` |
| **Web de administración** | Páginas para la administración, servidas por el mismo servidor. | `backend/web/` |

Tres roles, cada uno ve solo lo suyo:

- **Administración:** gestiona cuentas, la estructura de la unidad, comunicados, PQRS, reservas y consulta lo que pasa en portería.
- **Residente:** lee comunicados, radica PQRS, reserva zonas comunes, ve sus paquetes, autoriza visitantes y crea códigos QR de acceso.
- **Portería:** registra visitantes, vehículos y paquetes, y escanea los códigos QR.

## Tecnologías

| Parte | Tecnología |
| :--- | :--- |
| Servidor | Python 3.11 · Flask · SQLAlchemy y Alembic (migraciones) · PyJWT · gunicorn |
| Web de administración | Plantillas Jinja2 · openpyxl (archivos de Excel) |
| Base de datos | PostgreSQL 18 en producción · SQLite para pruebas rápidas |
| Avisos al celular | Firebase Cloud Messaging |
| App Android | Kotlin 1.9 · Jetpack Compose con Material 3 · Retrofit · ZXing (códigos QR) · `minSdk` 24 (Android 7.0) |
| Calidad | `unittest` · coverage · Ruff · pip-audit · GitHub Actions |

Las versiones exactas están en [`backend/requirements.txt`](backend/requirements.txt) y en [`android/app/build.gradle.kts`](android/app/build.gradle.kts).

## Producción

DOMUX corre en **Render** (servicio web y base de datos PostgreSQL en la nube). Todo está descrito en [`render.yaml`](render.yaml).

| Dato | Valor |
| :--- | :--- |
| Dirección del servidor | `https://domux-ga4.onrender.com/` |
| Descarga de la app | `https://domux-ga4.onrender.com/descargar` |
| Revisión de salud | `https://domux-ga4.onrender.com/api/health` |
| Rama que se despliega | `release/v1.0-reducida` |
| Servicio | Servicio web `domux-ga4` (Python 3.11.9, `gunicorn app:app`) |
| Base de datos | PostgreSQL 18 (`domux-db-reducida`), sin acceso desde fuera de Render |

**Cómo se despliega.** Cada cambio que se une a `release/v1.0-reducida` se publica solo en Render. Antes, el pipeline de GitHub Actions ya probó el servidor (en SQLite y en PostgreSQL), revisó las librerías y armó la app. Para crear el servicio desde cero: en el panel de Render, **New + › Blueprint** y elegir este repositorio.

**Variables de entorno de producción.** Se escriben en el panel de Render, nunca en el repositorio:

| Variable | Para qué sirve |
| :--- | :--- |
| `JWT_SECRET` | Clave que firma los tokens de sesión. Render la genera sola. |
| `DATABASE_URL` | Dirección de la base de datos. Render la conecta sola. |
| `SEED_ADMIN_PASSWORD`, `SEED_GUARD_PASSWORD`, `SEED_RESIDENT_PASSWORD` | Contraseñas de las cuentas iniciales de cada rol. |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Cuenta de servicio de Firebase, para los avisos al celular. Sin ella el servidor funciona, sin avisos. |

La lista completa de variables está en [`backend/.env.example`](backend/.env.example).

**App Android de producción.** La variante `prod` se conecta al servidor de Render. El pipeline arma su APK en cada cambio y se baja desde la pestaña **Actions** de GitHub (dura 14 días), o desde `/descargar`.

**Copias de seguridad.** El proyecto trae programas para copiar la base de PostgreSQL (se conservan las últimas 7) y para restaurarla. Cómo usarlos: [`backend/scripts/LEEME.md`](backend/scripts/LEEME.md).

**Seguridad.** Sesión con token JWT de 7 días, guardado cifrado en el celular. Cada ruta del servidor revisa el rol de quien la llama. El inicio de sesión se bloquea 15 minutos tras 5 intentos fallidos. Las claves nunca se suben a GitHub.

**Documentos legales.** La política de datos, los términos y los demás se leen sin iniciar sesión, y cada persona los acepta la primera vez que entra. Hoy son borradores de demostración que todavía no revisó una persona con conocimiento legal ([`backend/legal/LEEME.md`](backend/legal/LEEME.md)).

## Ejecución en local

Sirve para desarrollar y probar. Necesitas Python 3.11 o superior y, para la app, Android Studio con JDK 17.

**Servidor.** En PowerShell (Windows; en Linux o macOS cambia el cuarto comando por `source venv/bin/activate`):

```powershell
git clone https://github.com/MAICOL-ESNEIDER/domux-ga4.git
cd domux-ga4/backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env       # y escribe tus propios valores
python app.py
```

Queda en `http://localhost:5000/`. Sin configurar nada usa SQLite y crea cuentas de prueba; sus contraseñas quedan en `backend/instance/demo_credentials.txt` (ese archivo no se sube a GitHub).

**App Android.** Abre la carpeta `android/` con Android Studio, elige la variante `dev` en **Build Variants** y pulsa **Run**. En el emulador se conecta sola al servidor de tu computador; con un celular físico, escribe en `android/local.properties` la dirección del computador: `domux.dev.baseUrl=http://<IP-del-computador>:5000/`.

## Pruebas

Desde `backend/`:

```powershell
python -m unittest discover -s tests
```

Son más de 1.900 pruebas automáticas. Por defecto usan una base SQLite en memoria, así que no tocan ninguna base real. La app Android tiene sus pruebas en `android/app/src/test/`. En cada cambio, GitHub Actions ([`ci.yml`](.github/workflows/ci.yml)) corre las pruebas del servidor con cobertura mínima de 70 %, revisa el código y comprueba que la app compila.

## Estructura del repositorio

```text
.
├── android/                      → App Android (Kotlin y Jetpack Compose)
├── backend/                      → Servidor (API) y web de administración
│   ├── routes/                   → Las rutas de la API, por tema
│   ├── services/                 → Las reglas de negocio
│   ├── web/                      → Web de administración (plantillas y estilos)
│   ├── migrations/               → Cambios de la base de datos, en orden (Alembic)
│   ├── legal/                    → Textos de los documentos legales
│   ├── scripts/                  → Copias de seguridad y restauración
│   └── tests/                    → Pruebas automáticas
├── docs/                         → Documentos técnicos (contrato de la API, decisiones, pruebas)
├── Documentacion_Proyecto_ADSO/  → Documentación formal del proyecto (SENA ADSO)
├── .github/workflows/ci.yml      → Pipeline de pruebas y armado de la app
└── render.yaml                   → Descripción del servidor en Render
```

## Autores

| Integrante | Rol en el proyecto |
| :--- | :--- |
| Maicol Esneider Posada Callejas | Líder del proyecto, Scrum Master y líder técnico |
| Sebastián Lein Castro Grajales | Product Owner, analista y responsable de UX/UI |
| Nicolás Muñoz Hernández | Responsable de calidad y apoyo en UX/UI |

Para trabajar en el repositorio, lee [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Licencia

**Todos los derechos reservados** © 2026 Maicol Esneider Posada Callejas, Sebastián Lein Castro Grajales y Nicolás Muñoz Hernández. Que el código se pueda ver en GitHub no autoriza a usarlo, copiarlo ni distribuirlo sin permiso de los tres autores. Texto completo en [`LICENSE`](LICENSE). Las librerías de terceros conservan sus licencias, listadas en [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Más información

- [Documentación formal del proyecto](Documentacion_Proyecto_ADSO/) (formulación, requisitos, diseño, calidad, manuales y cierre)
- [Contrato de la API](docs/api/) (OpenAPI)
- [Registro de decisiones](docs/adr/registro-decisiones.md)
- [Criterios de diseño por rol](docs/diseno/criterios-por-rol.md)
- [Reporte de pruebas CIC-01](docs/testing/cic-01.md)
- [Historial de cambios](CHANGELOG.md)
