# DOMUX · Pendientes, ideas y decisiones

Última actualización: 2 de diciembre de 2026.

Este documento junta en un solo lugar **todo lo que se habló y se decidió** durante las correcciones de la versión 1 (MVP) para que no se pierda nada: lo que ya se hizo, lo que quedó aprobado para después y lo que se descartó para esta versión, con el motivo de cada cosa.

Cómo leerlo:

- **MVP (Versión 1)**: lo que se entrega ahora.
- **Versión 1.1**: mejoras cercanas, que se hacen justo después de la entrega.
- **Versión 2**: la versión completa (antes llamada «completa»).
- **Versión 3**: ideas más lejanas.
- **HU** = historia de usuario (una función explicada desde quien la usa). **QR** = el cuadrito que se escanea con la cámara. **PQRS** = peticiones, quejas, reclamos y sugerencias. **PIN** = clave corta de 6 números.

Regla de Jira que se mantiene: el MVP solo muestra lo que está **construido y funcionando**. Lo que no se construyó pasa a una versión futura (abajo está la lista).

---

## 1. Lo que se hizo en estas correcciones (MVP)

Todo está en ramas separadas, cada una con su PR (solicitud para unir el código). Nada se unió todavía: Maicol lo une después de probar en el celular.

| PR | Rama | Qué trae |
|----|------|----------|
| #51 | `fix/porteria-pantallas` | «Cambiar de guardia» solo en Portería; ocultar filtros también oculta los botones y la alerta; botón «+ Nuevo» arriba a la derecha; paquete sin fecha ni hora |
| #52 | `feat/paquetes-entrega-avisos` | Al entregar un paquete se pregunta quién lo recoge (dueño u otra persona con nombre y documento); recordatorio al dueño cada 8 horas durante 3 días; luego queda en rojo para el guardia con «llama al residente» |
| #53 | `feat/actualizar-solo` | Las pantallas se actualizan solas, en silencio, después de cada acción y cada 45 segundos, sin tocar lo que se está escribiendo (app y web) |
| #54 | `feat/registrar-visita` | Registrar visita con destino **Residente / Administración / Unidad** y tipo **Visitante / Domiciliario / Contratista**; la administración autoriza desde la app, la web o por la llamada del guardia; estadía con «Otro» de 1 a 30 días; QR automático desde 2 días |
| #55 | `feat/qr-escaneo` | Escáner vertical con marco; el guardia ve el estado del QR (vigente, vencido, revocado), cada persona con su documento y si ya entró o salió; el residente recibe aviso de cada entrada y salida; el residente puede ponerle nombre, reactivar y archivar sus QR |
| #56 | `feat/vehiculos` | Botón único de entrada/salida, contadores de vehículos, parqueaderos que se asignan al tocarlos, placas conocidas (si la placa ya vino antes, se autollenan los datos), avisos de tiempo también al residente |
| #57 | `feat/reservas` | Reservar el día completo o varios bloques seguidos, lista de espera, recordatorios (el día antes y 3 horas antes), aceptar el reglamento de la zona, vista «Hoy» del día para guardia y administración |
| #58 | `feat/admin-informes-ayuda` | Página «Informes» en la web (solo lectura) y QR de visitas creado por la administración a nombre de un residente |
| #59 | `feat/admin-app-ayuda` | Informes también en la app, con «Pendientes del día» arriba; «Ayudar a un residente» en la app y en la web; selector de fecha en la pestaña «Hoy» de reservas; la administración queda **solo viendo** los paquetes de los residentes |

**Orden recomendado para unir:** #52, #55, #56, #57, #58, #59 (van apilados, uno sobre el otro) y, en cualquier momento, #51, #53 y #54 (son independientes).

**Bases de datos:** hay 4 migraciones nuevas (0034 a 0037). Render las aplica sola al desplegar.

### Cómo quedó la administración

- **Paquetes:** solo consulta los de los residentes (no registra, no escanea, no escribe PIN, no genera códigos). Sí maneja los paquetes **de la unidad** (repuestos, materiales, plantas, herramientas). El servidor también lo exige, no solo la pantalla.
- **Informes:** números de paquetes, visitas, vehículos y reservas, solo para leer, con enlace a cada lista (donde está el Excel). Arriba, **«Pendientes del día»**: PQRS abiertas y vencidas, reservas por aprobar, visitas por autorizar, paquetes sin reclamar y vehículos pasados de tiempo. Cada fila lleva a su lista. También sale en el inicio de la web.
- **Ayudar a un residente:** se busca al residente y se le puede **reservar una zona, crear una PQRS o crear un QR de visitas**. Queda marcado como «Atención asistida» (se anota que lo hizo la administración), **no se guarda el motivo** y el residente recibe un aviso en la app de lo que se hizo por él. No autoriza visitas ni genera códigos de entrega: eso se resuelve en portería.
- **Web y app iguales:** toda función de administración que está en la app también está en la web (la web es solo de administración por ahora).

---

## 2. Aprobado para después (no se hizo todavía)

### Versión 1.1 (justo después de la entrega)

- **Permisos de trabajo** (decisión «opción C»): permiso por días para contratistas o visitantes frecuentes de la unidad, con una lista **«Autorizados hoy»** para el guardia, y la administración puede **extender** el permiso si hace falta más tiempo. **No existe ningún código de esto**: por eso sale del MVP.
- **Renovar la base de datos de Render antes del 10 de diciembre** (SCRUM-262).
- **Atar la sesión a la base de datos** y **probar en un celular real los avisos que llegan sin internet** (el 4 de diciembre, después de la exposición).
- **Autollenado completo de visitantes frecuentes**: hoy solo se reconoce la placa de un vehículo conocido; falta recordar también nombre, documento y tipo de la persona.
- **Vehículo dentro del registro de visita y del QR** (mejora 5 de vehículos): hoy el vehículo se registra aparte, en la pantalla de Vehículos.

### Versión 2 (la completa)

- **Cola sin internet para portería**: lo registrado sin conexión se guarda un momento y al volver la conexión se sube y se borra del celular. Ningún dato se queda guardado en el celular del guardia.
- **Archivos exportados con clave** (copias de respaldo y archivo histórico). Hoy solo se pide otra vez la contraseña del administrador antes de descargar.
- **Cambio de tema (claro, mixto, oscuro) en la app**. En la web ya existe; la app se queda con sus colores oscuros por ahora.
- **Recuperar la cuenta por correo**, además de por el administrador.
- **Chat entre vecinos:** solo un botón que abre WhatsApp.
- **Dinero:** recibos automáticos por apartamento, validar pagos, acuerdos de pago, comprobante subido por el residente y pasarela de pagos (Wompi/PSE). Estado de pago y finanzas completos.
- **Roles nuevos en la web:** revisor fiscal (solo lectura de todo lo financiero) y contador (solo lectura de pagos y exportar recaudos a Excel). **La web para todos los roles** (residentes, consejo, comité).
- **Clasificados** (función 11 de la lista completa).
- **Parqueadero arrendado a la unidad**, historial de traspasos de parqueadero y recordatorio de 6 meses.
- **«Apagar funciones»** por unidad (SCRUM-245).
- **Varias unidades** en un mismo sistema (hoy es una sola).
- **Importar datos desde Excel** (queda de último).
- **Logo nuevo** (octágono, dos dados, tres anillos, puntos de luz y núcleo, en la paleta de la app): guardado para usarlo después; falta decidir si la app mantiene la D en el menú y en el ícono.
- **Recordar en la web los correos o usuarios** de quienes entran, sin guardar la contraseña (falta definir la forma).

### Versión 3 / ideas lejanas

- Lectura de placas con la cámara.
- Parqueadero de residente prestado a visitantes.
- Idea de un chat solo para residentes y propietarios con fotos y audios, guardando en los servidores de DOMUX solo lo esencial y dejando lo demás en el celular o la nube de cada persona.

---

## 3. Descartado o aplazado para esta versión

Estas ideas se aprobaron como buenas, pero **se dejaron fuera del MVP a propósito**. Si alguna vuelve, entra por Versión 1.1 o 2.

| Idea | Por qué se dejó |
|------|-----------------|
| **Vehículo dentro del registro de visita y del QR** | Hace más largo el formulario de portería; por ahora el vehículo se registra aparte. Está en Versión 1.1 |
| **Invitados con QR en las reservas** | Pide un flujo nuevo completo (lista de invitados, QR por invitado, escaneo en la entrada de la zona) |
| **Entrega y recibo de la zona por el guardia, con foto** | Pide pantallas nuevas, fotos y reglas de daños; no es necesario para reservar |
| **Calendario mensual para el administrador** | La vista «Hoy» con selector de fecha y la página de reservas de la web ya cubren lo básico |
| **Permisos de trabajo (opción C)** | No se construyó; Versión 1.1 |
| **Autollenado completo de visitantes frecuentes** | Se hizo solo lo de la placa; Versión 1.1 |
| **Cámara para leer placas** | Cuesta más y depende de la luz; Versión 3 |
| **Parqueadero de residente para visitantes** | Complica las reglas de los parqueaderos; Versión 3 |
| **La administración autoriza visitas o genera códigos de entrega «ayudando» a un residente** | Se resuelve en portería con llamada, confirmación verbal y entrega manual con registro. Por eso «Ayudar a un residente» solo reserva, crea PQRS y crea QR |
| **Guardar el motivo de la «Atención asistida»** | Se decidió no guardarlo: solo se anota que la hizo la administración |
| **Modo sin internet** en la versión reducida | Versión 2 |
| **App para iPhone, cámaras, huella o torniquetes, videollamadas, inteligencia artificial, facturación electrónica, varios idiomas** | Excluidos del proyecto |
| **Plan funerario** en los extras del hogar | Se quitó; en mascotas solo se registra la vacunación al día y la desparasitación con la fecha de la última |

---

## 4. Reglas que quedaron decididas (para no discutirlas otra vez)

- **Administración en portería:** no registra visitas ni paquetes de los residentes. Solo registra por adelantado técnicos o contratistas de mantenimiento de zonas comunes y paquetes de la unidad; al guardia le aparece ese registro esperando.
- **Paquete de un residente:** se recibe y se guarda en portería sin pedirle permiso, y la app le avisa. La entrega se hace con el QR o escribiendo el PIN.
- **Recordatorio de paquete:** cada 8 horas durante 3 días al dueño; luego se marca en rojo al guardia con «llama al residente».
- **Visita para la administración o la unidad:** la tiene que aprobar la administración (app, web o llamada que hace el guardia).
- **Estadía de una visita:** hasta el máximo que fije la unidad (30 días); el QR automático se crea solo desde 2 días.
- **Motos** comparten un parqueadero de carro con cupo.
- **Reservas:** cada zona tiene su «modo de reserva», que configura el administrador (app y web). Una reserva nueva queda pendiente hasta que la administración la aprueba. Si el horario está lleno, se puede entrar a la lista de espera y se avisa al liberarse.
- **Actualización automática:** nunca debe recargar ni borrar lo que la persona está escribiendo.
- **Nada se borra:** los datos se guardan unos 5 años en la base y luego pasan a un archivo que se puede recuperar. Los paquetes tampoco se borran.
- **Cuenta bloqueada** 15 minutos tras los intentos fallidos de clave.
- **Contraseña restablecida por el administrador:** la persona debe cambiarla por una propia al entrar.
- **Exportar a Excel e importar el censo:** solo en la web de administración, no en la app.
- **Funciones solo de residentes** (por ejemplo, reactivar o archivar sus QR) van solo en la app.
- **Guardias:** lo ideal es una tablet propia de la portería o un celular de trabajo, no el celular personal.

---

## 5. Lo que debe hacer Maicol

- Cambiar las contraseñas de Render y de los archivos `.env`, y el `JWT_SECRET`.
- Confirmar el ambiente de `firma-apk` en GitHub.
- Firmar el acta y la declaración de uso de IA (SCRUM-233).
- Revisar que Render haya desplegado bien e instalar el APK nuevo.
- Probar en un celular real los avisos sin internet y la sesión atada a la base (4 de diciembre).
- Renovar la base de datos de Render antes del 10 de diciembre (SCRUM-262).
- En Jira, ordenar las 14 tareas terminadas que no tienen sprint.
- Aprobar o rechazar, uno por uno, los dos diagramas pendientes de la documentación.

---

## 6. Qué probar en el celular (administración)

1. **Más → Informes:** salen «Pendientes del día» arriba y los números abajo; tocar una fila abre la lista correcta.
2. **Más → Ayudar a un residente:** buscar un residente; probar los tres botones; el residente debe recibir un aviso.
3. **Portería → Paquetes (como administrador):** no deben aparecer «Escanear código» ni «Escribir PIN».
4. **Reservas → Hoy:** elegir otro día con «Elegir otro día» y volver con «Volver a hoy».
5. **Web:** Informes, Ayudar a un residente y el inicio muestran los mismos pendientes.
