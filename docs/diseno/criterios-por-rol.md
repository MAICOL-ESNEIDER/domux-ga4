# Criterios de diseño de DOMUX por rol

Estos son los criterios con los que se revisó y se corrigió el diseño de la app y de la página web.
**Los colores no se tocan**: la paleta de DOMUX (`DomuxColor`) queda igual. Solo cambian el orden, el
tamaño, los espacios y qué se muestra y qué se esconde.

## De dónde salen

- **Material Design (Google):** botones y zonas táctiles de al menos 48 dp; un icono pequeño de 24 dp
  lleva alrededor el espacio que completa los 48 dp.
- **WCAG 2.2 (accesibilidad):** el mínimo absoluto de un objetivo táctil es 24 dp; el contraste del
  texto es de 4,5 a 1 (3 a 1 en texto grande); nada se explica solo con color.
- **10 reglas de usabilidad de Nielsen:** estado visible, lenguaje del usuario, control y libertad,
  consistencia (la misma cosa se llama y se ve igual en todas partes), prevención de errores
  (pedir confirmación antes de borrar), reconocer en vez de recordar y diseño minimalista.
- **Divulgación progresiva:** se muestra primero lo necesario y el resto queda a un toque de distancia.
- **Paneles de control:** un resumen que se entiende de un vistazo y, de ahí, el detalle.

## Reglas para todos los roles

1. Una acción principal por pantalla (botón lleno). Las demás son botones con borde.
2. Todo lo que se toca mide al menos 48 dp de alto; los botones principales, 52 dp o más.
3. Entre dos zonas táctiles hay al menos 8 dp de espacio.
4. Una misma función vive en **un solo lugar**. Si dos botones llevan al mismo sitio, se deja uno.
5. Cada pantalla tiene un título claro y no pasa de 3 bloques grandes antes de que empiece la lista.
6. El texto no baja de 14 sp en lo importante ni de 12 sp en lo secundario; todo debe verse bien con
   el texto en tamaño grande.
7. Las acciones que borran o no se pueden deshacer piden confirmación.
8. Los nombres son los mismos en la app y en la web («Comunicados», «Usuarios», «Archivados»).
9. Lo poco usado va en «Más» o dentro de un bloque que se abre; lo muy usado va a la vista.

## Residente: sencillo y claro

Qué necesita: ver sus avisos, sus paquetes y visitas, reservar, escribir una PQRS y abrir su QR.

- Máximo 5 botones de acción visibles en el inicio; lo demás en «Mi hogar».
- Pocas palabras por tarjeta; fechas y estados en forma corta y con la misma forma siempre.
- Formularios cortos, un campo por línea, con el teclado correcto y el botón principal abajo.
- Si una lista está vacía, decir qué pasó y qué hacer ahora.

## Guardia: rápido y de un vistazo

Qué necesita: registrar visitas, paquetes y vehículos, escanear QR, cambiar de turno; muchas veces de pie
y con una mano, en una tablet de portería.

- Botones grandes (56 dp o más) en lo que se usa muchas veces por turno.
- Registrar una visita o un paquete en 3 toques o menos desde el inicio.
- Lo que se hace todo el día (visitas de hoy, paquetes por entregar) no se esconde en «Más».
- Texto grande y buen contraste: se lee de lejos y con luz fuerte.
- Nada de datos personales de más a la vista (se muestra solo lo que hace falta).

## Administrador: mucha información, bien ordenada

Qué necesita: atender lo urgente del día y entrar a configurar y a consultar.

- El inicio muestra primero lo que hay que atender hoy (pendientes) y después los accesos.
- Los datos y las reglas poco usadas van en bloques que se abren, no todos desplegados.
- Una sola ruta para cada función (no el mismo botón en dos o tres pantallas).
- Listas con filtros y búsqueda arriba y las acciones masivas aparte de las de cada fila.
- Los formularios largos se parten en secciones con título.

## Cómo se comprobó

1. Fotos automáticas de cada pantalla con datos de mentira (CI «Pantallas»), en celular, tablet y texto muy grande.
2. Revisión de contraste y de tamaño de botones y textos contra estas reglas.
3. Después de cada corrección, las fotos se sacan de nuevo y se comparan.
