@file:OptIn(ExperimentalLayoutApi::class)

package com.dracknoval.domux

import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.mutableStateListOf
import com.dracknoval.domux.data.CreateVisitQrPassRequest
import com.dracknoval.domux.data.QrVehicle
import com.dracknoval.domux.data.QrVisitor
import com.dracknoval.domux.data.RegisterVisitRequest
import com.dracknoval.domux.data.ResidentSummary
import com.dracknoval.domux.data.Visit
import com.dracknoval.domux.data.VisitQrPass
import com.dracknoval.domux.data.qrStatusText
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale
import com.dracknoval.domux.ui.theme.DomuxColor

// Pantallas de visitas: historial con filtros, entrada y salida con estadía prevista, registro,
// ingreso por QR y los códigos QR del residente (HU-027 y HU-030 a HU-033). La lógica está en
// VisitsViewModel; aquí solo se dibuja y se avisa con lambdas.

/** El día de hace [daysAgo] días como AAAA-MM-DD (hora del teléfono, que es la de Colombia). */
private fun dayText(daysAgo: Int): String {
    val calendar = Calendar.getInstance()
    calendar.add(Calendar.DAY_OF_YEAR, -daysAgo)
    return SimpleDateFormat("yyyy-MM-dd", Locale.US).format(calendar.time)
}

private fun approvalLabel(status: String): String = when (status) {
    "aprobada" -> "Autorizada"
    "rechazada" -> "Rechazada"
    else -> "Pendiente"
}

/** La visita entró y todavía no registra salida. */
private fun Visit.isInside(): Boolean = enteredAt != null && exitedAt == null

// ---------------------------------------------------------------------------
// Historial (HU-030 y HU-032)
// ---------------------------------------------------------------------------

@Composable
fun VisitListSection(
    modifier: Modifier,
    state: VisitsUiState,
    isResident: Boolean,
    isGuard: Boolean,
    onStatusFilter: (String?) -> Unit,
    onInsideOnly: (Boolean) -> Unit,
    onSearch: (String) -> Unit,
    onDates: (from: String, to: String) -> Unit,
    onClearFilters: () -> Unit,
    onRefresh: () -> Unit,
    onLoadMore: () -> Unit,
    onDecision: (Visit, String) -> Unit,
    onAuthorizeByCall: (Visit) -> Unit,
    onRejectByCall: (Visit) -> Unit = {},
    onEntry: (Visit) -> Unit,
    onExit: (Visit) -> Unit,
    // El texto con el que abre la caja de búsqueda (lo deja puesto el buscador general).
    initialSearch: String = "",
    // Avisa si el buscador y los filtros están a la vista (para esconder los botones de arriba).
    onBarExpandedChange: (Boolean) -> Unit = {}
) {
    // El texto del buscador vive aquí y el ViewModel recibe el valor ya aplicado, tras una pausa.
    var searchText by rememberSaveable { mutableStateOf(initialSearch) }
    LaunchedEffect(searchText) {
        if (searchText.isNotBlank()) delay(300)
        onSearch(searchText)
    }
    val statusFilters = listOf<Pair<String, String?>>(
        "Todas" to null,
        "Pendientes" to "pendiente",
        "Autorizadas" to "aprobada",
        "Rechazadas" to "rechazada"
    )
    val dateRangeSet = state.dateFrom.isNotBlank() || state.dateTo.isNotBlank()
    val filtering = state.statusFilter != null || state.insideOnly || dateRangeSet || searchText.isNotBlank()

    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        // El buscador con el botón «Filtros»: estado, sin salida y fechas se eligen en la hoja.
        val activeFilters = buildList {
            state.statusFilter?.let { status ->
                val label = statusFilters.firstOrNull { it.second == status }?.first ?: status
                add(DomuxActiveFilter("Estado: $label") { onStatusFilter(null) })
            }
            if (state.insideOnly) add(DomuxActiveFilter("Sin salida") { onInsideOnly(false) })
            if (dateRangeSet) {
                add(
                    DomuxActiveFilter("Fechas: ${state.dateFrom.ifBlank { "…" }} a ${state.dateTo.ifBlank { "…" }}") {
                        onDates("", "")
                    }
                )
            }
        }
        DomuxSearchFilterBar(
            active = activeFilters,
            onClearFilters = {
                onStatusFilter(null)
                onInsideOnly(false)
                onDates("", "")
            },
            search = searchText,
            onSearch = { searchText = it },
            searchLabel = "Buscar visita",
            searchHint = "Visitante, residente o apartamento",
            sheetTitle = "Filtros de visitas",
            onExpandedChange = onBarExpandedChange
        ) {
            DomuxFilterGroup("Estado") {
                statusFilters.forEach { (label, value) ->
                    DomuxFilterOption(label, state.statusFilter == value) { onStatusFilter(value) }
                }
            }
            // Las que entraron y todavía no registran salida (HU-032).
            DomuxFilterGroup("Salida") {
                DomuxFilterOption("Solo las que no han salido", state.insideOnly) { onInsideOnly(!state.insideOnly) }
            }
            DomuxFilterGroup("Fechas") {
                DomuxFilterOption("Hoy", state.dateFrom == dayText(0) && state.dateTo == dayText(0)) {
                    onDates(dayText(0), dayText(0))
                }
                DomuxFilterOption("Últimos 7 días", state.dateFrom == dayText(6) && state.dateTo == dayText(0)) {
                    onDates(dayText(6), dayText(0))
                }
                DomuxFilterOption("Últimos 30 días", state.dateFrom == dayText(29) && state.dateTo == dayText(0)) {
                    onDates(dayText(29), dayText(0))
                }
                DomuxFilterOption("Sin fechas", !dateRangeSet) { onDates("", "") }
            }
            DatePickerField("Desde", state.dateFrom, { onDates(it, state.dateTo) })
            DatePickerField("Hasta", state.dateTo, { onDates(state.dateFrom, it) })
        }
        // El ícono de recargar de la barra de arriba vuelve a pedir las visitas.
        OnScreenRefresh(onRefresh)
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            // Deja libre abajo el sitio del botón redondo «+ Nuevo».
            contentPadding = PaddingValues(bottom = 80.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            if (state.visits.isEmpty()) {
                item {
                    DomuxCard(Modifier.fillMaxWidth()) {
                        Column(
                            modifier = Modifier.padding(16.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Text(
                                when {
                                    state.loading -> "Cargando visitas..."
                                    filtering -> "No hay visitas que coincidan con los filtros actuales."
                                    else -> "No hay visitas registradas."
                                }
                            )
                            if (filtering && !state.loading) {
                                TextButton(onClick = {
                                    searchText = ""
                                    onClearFilters()
                                }) { Text("Limpiar filtros y ver todas") }
                            }
                        }
                    }
                }
            }
            items(state.visits, key = { "visit-${it.id}" }) { visit ->
                VisitCard(
                    visit = visit,
                    isResident = isResident,
                    isGuard = isGuard,
                    isAdmin = !isResident && !isGuard,
                    busy = state.busy,
                    onDecision = { onDecision(visit, it) },
                    onAuthorizeByCall = { onAuthorizeByCall(visit) },
                    onRejectByCall = { onRejectByCall(visit) },
                    onEntry = { onEntry(visit) },
                    onExit = { onExit(visit) }
                )
            }
            if (state.page.page < state.page.totalPages) {
                item {
                    TextButton(
                        onClick = onLoadMore,
                        enabled = !state.loadingMore,
                        modifier = Modifier.fillMaxWidth()
                    ) { Text(if (state.loadingMore) "Cargando..." else "Ver más visitas") }
                }
            }
        }
    }
}

@Composable
private fun VisitCard(
    visit: Visit,
    isResident: Boolean,
    isGuard: Boolean,
    isAdmin: Boolean,
    busy: Boolean,
    onDecision: (String) -> Unit,
    onAuthorizeByCall: () -> Unit,
    onRejectByCall: () -> Unit,
    onEntry: () -> Unit,
    onExit: () -> Unit
) {
    DomuxCard(Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(5.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    visit.visitorName,
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.weight(1f)
                )
                DomuxStatusBadge(
                    approvalLabel(visit.approvalStatus),
                    when (visit.approvalStatus) {
                        "aprobada" -> DomuxBadgeTone.SUCCESS
                        "rechazada" -> DomuxBadgeTone.ALERT
                        else -> DomuxBadgeTone.PROGRESS
                    }
                )
            }
            Text("${visit.type.replaceFirstChar(Char::uppercase)} · ${whenText(visit.createdAt)}")
            when (visit.destination) {
                "administracion" -> Text("Viene a: la administración")
                "unidad" -> Text("Viene a: la unidad (zonas comunes)")
                else -> Text("Para: ${visit.residentName.orEmpty()} · ${visit.apartment.orEmpty()}")
            }
            if (visit.mediaConsent && !visit.visitorDocument.isNullOrBlank()) {
                Text("Documento: ${visit.visitorDocument}")
            } else if (visit.documentRefused) {
                Text("Documento: no quiso darlo")
            }
            MediaAttachmentChip(visit.visitorPhotoUrl, visit.visitorPhotoType, "Foto del visitante")
            visit.description?.takeIf { it.isNotBlank() }?.let { Text("Pedido: $it") }
            visit.enteredAt?.let { Text("Última entrada: ${whenText(it)}") }
            visit.exitedAt?.let { Text("Última salida: ${whenText(it)}") }
            // Estadía prevista y cuánto lleva adentro (HU-031).
            visit.expectedStayMinutes?.let { Text("Estadía prevista: ${durationText(it)}") }
            if (visit.isInside()) {
                visit.insideMinutes?.let { Text("Lleva adentro: ${durationText(it)}") }
                if (visit.isOverstay) {
                    DomuxStatusBadge("Pasó la estadía prevista", DomuxBadgeTone.ALERT)
                } else {
                    DomuxStatusBadge("Dentro de la unidad", DomuxBadgeTone.PROGRESS)
                }
            }
            Text(
                "Autorización: " + when (visit.authorizationMethod) {
                    "llamada" -> "por llamada"
                    "qr" -> "por QR"
                    "app" -> "desde la app"
                    "administracion" -> "por la administración"
                    else -> "pendiente"
                }
            )
            visit.events.orEmpty().forEach { event ->
                Text(
                    "${event.type} · ${whenText(event.createdAt)} · " +
                        "${event.method} · ${event.actorName.orEmpty()}",
                    style = MaterialTheme.typography.bodySmall
                )
            }
            // La administración decide sobre las visitas que vienen a ella o a la unidad (las de un apartamento las decide el residente).
            val adminDecides = isAdmin && visit.destination in listOf("administracion", "unidad")
            if ((isResident || adminDecides) && visit.approvalStatus == "pendiente") {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    TextButton(onClick = { onDecision("aprobada") }, enabled = !busy) { Text("Autorizar") }
                    TextButton(onClick = { onDecision("rechazada") }, enabled = !busy) { Text("Rechazar") }
                }
            }
            if (isGuard && visit.approvalStatus == "pendiente") {
                // Guía para autorizar por teléfono cuando el residente no responde en la app.
                CallGuide(visit, busy, onAuthorizeByCall, onRejectByCall)
            }
            if (isGuard && visit.approvalStatus == "aprobada") {
                if (visit.enteredAt == null || (visit.exitedAt != null && visit.exitReturning)) {
                    TextButton(onClick = onEntry, enabled = !busy) { Text("Registrar entrada") }
                } else if (visit.exitedAt != null && !visit.exitReturning) {
                    Text("Salida definitiva. Si vuelve, registra una nueva solicitud.")
                } else {
                    TextButton(onClick = onExit, enabled = !busy) { Text("Registrar salida") }
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Ventanas de entrada, salida y visitas sin salida
// ---------------------------------------------------------------------------

/** El guardia registra la entrada y, si quiere, anota cuánto se quedará la visita (HU-031). */
@Composable
fun VisitEntryDialog(
    visit: Visit,
    busy: Boolean,
    onConfirm: (stayMinutes: Int?) -> Unit,
    onDismiss: () -> Unit
) {
    var stay by remember { mutableStateOf(visit.expectedStayMinutes) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Registrar entrada") },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Text("${visit.visitorName} · ${visit.apartment.orEmpty()}")
                StayChips(stay, { stay = it })
                Text(
                    "Si pasa ese tiempo y no ha salido, la portería recibe un aviso.",
                    style = MaterialTheme.typography.bodySmall
                )
            }
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = { onConfirm(stay) }) { Text("Registrar entrada") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } }
    )
}

/** La salida de una visita: si vuelve hoy puede entrar de nuevo, si no, la salida es definitiva. */
@Composable
fun VisitExitDialog(
    visit: Visit,
    busy: Boolean,
    onConfirm: (returningToday: Boolean) -> Unit,
    onDismiss: () -> Unit
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Registrar salida") },
        text = { Text("¿${visit.visitorName} volverá a ingresar hoy?") },
        confirmButton = {
            TextButton(enabled = !busy, onClick = { onConfirm(true) }) { Text("Sí, regresa hoy") }
        },
        dismissButton = {
            TextButton(enabled = !busy, onClick = { onConfirm(false) }) { Text("No, salida definitiva") }
        }
    )
}

/** Las visitas que siguen adentro; el guardia que entra al turno las ve de una vez (HU-032). */
@Composable
fun VisitsInsideDialog(visits: List<Visit>, onSeeList: () -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Visitas que siguen adentro (${visits.size})") },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(
                    "Estas visitas entraron y todavía no tienen salida registrada. Revisa si ya se fueron.",
                    style = MaterialTheme.typography.bodySmall
                )
                visits.forEach { visit ->
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(visit.visitorName, style = MaterialTheme.typography.titleSmall)
                        Text(
                            "${visit.apartment.orEmpty()} · desde ${whenText(visit.enteredAt)}",
                            style = MaterialTheme.typography.bodySmall
                        )
                        visit.insideMinutes?.let {
                            Text("Lleva ${durationText(it)}", style = MaterialTheme.typography.bodySmall)
                        }
                        if (visit.isOverstay) {
                            DomuxStatusBadge("Pasó la estadía prevista", DomuxBadgeTone.ALERT)
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onSeeList) { Text("Ver en la lista") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cerrar") } }
    )
}

// ---------------------------------------------------------------------------
// Registro de una visita (guardia)
// ---------------------------------------------------------------------------

@Composable
fun VisitRegistrationSection(
    modifier: Modifier,
    initialType: String = "",
    busy: Boolean,
    onMessage: (String) -> Unit,
    onRegister: (request: RegisterVisitRequest, onSuccess: () -> Unit) -> Unit
) {
    // A quién viene: un residente (se busca), la administración o la unidad (zonas comunes).
    var destination by rememberSaveable { mutableStateOf("residente") }
    var resident by remember { mutableStateOf<ResidentSummary?>(null) }
    var visitorName by rememberSaveable { mutableStateOf("") }
    var visitorDocument by rememberSaveable { mutableStateOf("") }
    // «Llegó alguien» deja elegido el tipo; sin él, es una visita.
    var visitorType by rememberSaveable(initialType) {
        mutableStateOf(initialType.takeIf { it in setOf("visitante", "domiciliario", "contratista") } ?: "visitante")
    }
    // «dio» o «no»: el guardia siempre pide el documento y anota si la persona lo dio.
    var documentChoice by rememberSaveable { mutableStateOf("") }
    var photoUrl by remember { mutableStateOf<String?>(null) }
    var photoType by remember { mutableStateOf<String?>(null) }
    var photoName by remember { mutableStateOf<String?>(null) }
    var description by rememberSaveable { mutableStateOf("") }
    var stay by remember { mutableStateOf<Int?>(null) }
    var attempted by rememberSaveable { mutableStateOf(false) }

    Column(
        modifier = modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        DomuxCard(Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Text("Registrar visita", style = MaterialTheme.typography.titleMedium)
                Text("¿A quién viene?", style = MaterialTheme.typography.titleSmall)
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    listOf(
                        "residente" to "Un residente",
                        "administracion" to "La administración",
                        "unidad" to "La unidad"
                    ).forEach { (value, label) ->
                        FilterChip(
                            selected = destination == value,
                            onClick = { destination = value },
                            label = { Text(label) }
                        )
                    }
                }
                when (destination) {
                    "residente" -> DomuxResidentSearchField(resident, { resident = it })
                    "administracion" -> Text(
                        "La administración decide si lo deja pasar: le llega el aviso y también puedes llamarla.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = DomuxColor.TextSoft
                    )
                    else -> Text(
                        "Para las zonas comunes (técnicos, contratistas). La administración decide si lo deja pasar.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = DomuxColor.TextSoft
                    )
                }
                OutlinedTextField(
                    value = visitorName,
                    onValueChange = { visitorName = it },
                    label = { Text("Nombre del visitante *") },
                    isError = attempted && visitorName.isBlank(),
                    supportingText = {
                        if (attempted && visitorName.isBlank()) Text("El nombre es obligatorio")
                    },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    listOf("visitante", "domiciliario", "contratista").forEach { type ->
                        FilterChip(
                            selected = visitorType == type,
                            onClick = { visitorType = type },
                            label = { Text(type.replaceFirstChar(Char::uppercase)) }
                        )
                    }
                }
                VisitorDocumentSection(
                    choice = documentChoice,
                    onChoice = { chosen ->
                        documentChoice = chosen
                        if (chosen != DOCUMENT_GIVEN) {
                            // Sin documento no se guarda nada de la persona: ni el número ni la foto.
                            visitorDocument = ""
                            photoUrl = null
                            photoType = null
                            photoName = null
                        }
                    },
                    document = visitorDocument,
                    onDocument = { visitorDocument = it },
                    attempted = attempted
                )
                // La foto es opcional y solo se guarda si la persona dio su documento (así lo permite la ley).
                if (documentChoice == DOCUMENT_GIVEN) {
                    Text("Foto del visitante (opcional)", style = MaterialTheme.typography.titleSmall)
                    MediaAttachmentPicker(
                        photoName,
                        { url, type, name ->
                            photoUrl = url
                            photoType = type
                            photoName = name
                        },
                        onMessage,
                        kinds = AttachmentKinds.PHOTO,
                        onClear = { photoUrl = null; photoType = null; photoName = null }
                    )
                }
                if (visitorType != "visitante") {
                    OutlinedTextField(
                        value = description,
                        onValueChange = { description = it.take(250) },
                        label = {
                            Text(
                                if (visitorType == "domiciliario") "Detalles del pedido (opcional)"
                                else "Detalles del trabajo (opcional)"
                            )
                        },
                        modifier = Modifier.fillMaxWidth()
                    )
                }
                StayChips(stay, { stay = it })
                if (destination == "residente" && (stay ?: 0) >= 2 * 24 * 60) {
                    Text(
                        "Como se queda 2 días o más, DOMUX le crea un QR cuando el residente lo autorice y entre.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = DomuxColor.TextSoft
                    )
                }
                Button(
                    onClick = {
                        attempted = true
                        val target = resident
                        val given = documentChoice == DOCUMENT_GIVEN
                        val documentProblem = when {
                            documentChoice.isEmpty() -> DOCUMENT_MISSING_TEXT
                            given && visitorDocument.isBlank() ->
                                "Escribe el número del documento o marca «No quiso darlo»."
                            else -> null
                        }
                        if (destination == "residente" && target == null) {
                            onMessage("Selecciona el residente al que viene.")
                        } else if (visitorName.isBlank()) {
                            onMessage("Escribe el nombre del visitante.")
                        } else if (documentProblem != null) {
                            onMessage(documentProblem)
                        } else {
                            val request = RegisterVisitRequest(
                                residentId = if (destination == "residente") target?.id else null,
                                destination = destination,
                                visitorName = visitorName.trim(),
                                type = visitorType,
                                visitorDocument = if (given) visitorDocument.trim() else null,
                                documentRefused = documentChoice == DOCUMENT_REFUSED,
                                // Al dar el documento después del aviso, la persona acepta que se guarde.
                                mediaConsent = given,
                                mediaUrl = if (given) photoUrl else null,
                                mediaType = if (given) photoType else null,
                                description = if (visitorType != "visitante") description.trim().ifEmpty { null } else null,
                                expectedStayMinutes = stay
                            )
                            onRegister(request) {
                                resident = null
                                visitorName = ""
                                visitorDocument = ""
                                documentChoice = ""
                                photoUrl = null
                                photoType = null
                                photoName = null
                                description = ""
                                stay = null
                                attempted = false
                            }
                        }
                    },
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Registrar visita") }
            }
        }
    }
}

private const val DOCUMENT_GIVEN = "dio"
private const val DOCUMENT_REFUSED = "no"
private const val DOCUMENT_MISSING_TEXT =
    "Pide el documento a la persona. Si no lo quiere dar, marca «No quiso darlo»."

/**
 * El documento del visitante. El guardia siempre lo pide y antes le dice a la persona para qué es
 * (aviso de la Ley 1581 de 2012, de protección de datos). Si lo da, se anota con su número; si no
 * lo quiere dar, queda anotado así. Con las dos opciones la visita se registra.
 */
@Composable
private fun VisitorDocumentSection(
    choice: String,
    onChoice: (String) -> Unit,
    document: String,
    onDocument: (String) -> Unit,
    attempted: Boolean
) {
    Text("Documento del visitante *", style = MaterialTheme.typography.titleSmall)
    Text(
        "Antes de pedirlo, dile a la persona: «Le pedimos su documento solo para saber quién entra a la " +
            "unidad y por seguridad. Lo guarda la administración, no se usa para nada más y usted puede " +
            "pedirle verlo, corregirlo o borrarlo.»",
        style = MaterialTheme.typography.bodyMedium,
        color = DomuxColor.TextSoft
    )
    Column(Modifier.selectableGroup()) {
        DocumentChoiceRow("Dio su documento", choice == DOCUMENT_GIVEN) { onChoice(DOCUMENT_GIVEN) }
        DocumentChoiceRow("No quiso darlo", choice == DOCUMENT_REFUSED) { onChoice(DOCUMENT_REFUSED) }
    }
    when (choice) {
        DOCUMENT_GIVEN -> {
            val missing = attempted && document.isBlank()
            OutlinedTextField(
                value = document,
                onValueChange = { if (it.length <= 40) onDocument(it) },
                label = { Text("Número de documento *") },
                isError = missing,
                supportingText = {
                    Text(
                        if (missing) "Escribe el número del documento"
                        else "Queda anotado que la persona aceptó que se guarde su documento y, si la tomas, su foto."
                    )
                },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
        }
        DOCUMENT_REFUSED -> Text(
            "Queda anotado que no quiso darlo. La visita se registra igual y quien la recibe decide si la deja entrar.",
            style = MaterialTheme.typography.bodyMedium
        )
        else -> if (attempted) {
            Text(DOCUMENT_MISSING_TEXT, color = DomuxColor.Bad, style = MaterialTheme.typography.bodyMedium)
        }
    }
}

/** Una opción de la pregunta del documento; toda la fila se toca (mínimo 48 dp de alto). */
@Composable
private fun DocumentChoiceRow(text: String, selected: Boolean, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .selectable(selected = selected, onClick = onClick, role = Role.RadioButton),
        verticalAlignment = Alignment.CenterVertically
    ) {
        RadioButton(selected = selected, onClick = null)
        Text(text, modifier = Modifier.padding(start = 8.dp))
    }
}

// ---------------------------------------------------------------------------
// Ingreso y salida por QR (guardia)
// ---------------------------------------------------------------------------

@Composable
fun QrEntrySection(
    modifier: Modifier,
    state: VisitsUiState,
    onScan: () -> Unit,
    onMessage: (String) -> Unit,
    onEnterNew: (name: String, stayMinutes: Int?, onSuccess: () -> Unit) -> Unit,
    onLinkVisit: (Visit) -> Unit,
    onReenter: (Visit) -> Unit,
    onExit: (Visit) -> Unit,
    onEnterVehicle: () -> Unit = {},
    onSkipVehicle: () -> Unit = {}
) {
    // Solo se escribe un nombre cuando el QR no trae a nadie anotado (QR viejos); si no, se toca a la persona.
    var visitorName by rememberSaveable { mutableStateOf("") }
    var stay by remember { mutableStateOf<Int?>(null) }
    val inspection = state.qrInspection

    Column(
        modifier = modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        DomuxCard(Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text("Ingreso y salida por QR", style = MaterialTheme.typography.titleMedium)
                Button(onClick = onScan, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text("Escanear QR") }
                if (inspection == null) {
                    Text(
                        "Escanea el QR que le mostró el visitante para ver quién lo creó, quiénes vienen, " +
                            "quién ya entró y los cupos que quedan.",
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                inspection?.let { scanned ->
                    val pass = scanned.qrPass
                    val people = pass?.people.orEmpty()
                    // Quién lo creó: el residente y su apartamento.
                    Text(
                        "${scanned.residentName.orEmpty()} · ${scanned.apartment.orEmpty()}",
                        style = MaterialTheme.typography.titleSmall
                    )
                    pass?.label?.takeIf { it.isNotBlank() }?.let { Text("QR: $it") }
                    Text("Válido del ${pass?.validFrom.orEmpty()} al ${pass?.validUntil.orEmpty()}")
                    // El estado del QR, bien visible: un QR revocado, vencido o que aún no empieza no deja entrar a nadie nuevo.
                    when (pass?.status) {
                        "revocado" -> DomuxStatusBadge("QR revocado por el residente", DomuxBadgeTone.ALERT)
                        "vencido" -> DomuxStatusBadge("QR vencido", DomuxBadgeTone.ALERT)
                        "por_empezar" -> DomuxStatusBadge("Este QR todavía no empieza a valer", DomuxBadgeTone.ALERT)
                        else -> if (!scanned.canRegister) DomuxStatusBadge("Este QR no se puede usar", DomuxBadgeTone.ALERT)
                            else DomuxStatusBadge("QR vigente", DomuxBadgeTone.SUCCESS)
                    }
                    if (!scanned.canRegister) {
                        Text(
                            "No deja entrar a nadie nuevo. Solo puedes registrar la salida de quien sigue adentro.",
                            style = MaterialTheme.typography.bodyMedium
                        )
                    }
                    Text(
                        "Registrados: ${pass?.registeredPeople ?: 0}/${pass?.maxPeople ?: 0} · " +
                            "Disponibles: ${pass?.remainingPeople ?: 0}"
                    )
                    pass?.vehicle?.let { vehicle ->
                        Text("Vienen en: ${vehicle.describe()}", style = MaterialTheme.typography.bodyMedium)
                        if (state.qrVehicleVisitId != null) {
                            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Button(onClick = onEnterVehicle, enabled = !state.busy) { Text(if (vehicle.type == "moto") "Registrar entrada de la moto" else "Registrar entrada del carro") }
                                TextButton(onClick = onSkipVehicle) { Text("No entra") }
                            }
                        }
                    }
                    if (scanned.canRegister) StayChips(stay, { stay = it })
                    if (people.isNotEmpty()) {
                        Text("Personas del QR", style = MaterialTheme.typography.titleSmall)
                        people.forEach { person ->
                            val visit = scanned.registeredVisits.orEmpty().firstOrNull { it.id == person.visitId }
                            Column(
                                modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                                verticalArrangement = Arrangement.spacedBy(2.dp)
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(person.name, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
                                    when (person.status) {
                                        "dentro" -> DomuxStatusBadge("Dentro", DomuxBadgeTone.PROGRESS)
                                        "salio" -> DomuxStatusBadge("Ya salió", DomuxBadgeTone.SUCCESS)
                                        else -> DomuxStatusBadge("Esperando", DomuxBadgeTone.PROGRESS)
                                    }
                                }
                                person.document?.takeIf { it.isNotBlank() }?.let { document ->
                                    Text(
                                        "Documento: $document",
                                        style = MaterialTheme.typography.bodyMedium,
                                        color = DomuxColor.TextSoft
                                    )
                                }
                                when (person.status) {
                                    "pendiente" -> if (scanned.canRegister) {
                                        Button(
                                            onClick = { onEnterNew(person.name, stay) {} },
                                            enabled = !state.busy,
                                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                                        ) { Text("Entra ${person.name.substringBefore(' ')} · verifica el documento") }
                                    }
                                    "dentro" -> if (visit != null) {
                                        OutlinedButton(
                                            onClick = { onExit(visit) },
                                            enabled = !state.busy,
                                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                                        ) { Text("Registrar salida de ${person.name.substringBefore(' ')}") }
                                    }
                                    else -> if (visit != null && scanned.canRegister) {
                                        OutlinedButton(
                                            onClick = { onReenter(visit) },
                                            enabled = !state.busy,
                                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                                        ) { Text("Vuelve a entrar: ${person.name.substringBefore(' ')}") }
                                    }
                                }
                            }
                        }
                    } else {
                        // QR sin personas anotadas: la única vez que hay que escribir el nombre.
                        if (scanned.canRegister) {
                            OutlinedTextField(
                                value = visitorName,
                                onValueChange = { visitorName = it },
                                label = { Text("Nombre de quien ingresa") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Button(
                                onClick = {
                                    if (visitorName.isBlank()) {
                                        onMessage("Escribe el nombre del visitante.")
                                    } else {
                                        onEnterNew(visitorName, stay) {
                                            visitorName = ""
                                            stay = null
                                        }
                                    }
                                },
                                enabled = !state.busy,
                                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                            ) { Text("Registrar ingreso") }
                        }
                        scanned.inside.orEmpty().forEach { visit ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text("${visit.visitorName} está dentro", modifier = Modifier.weight(1f))
                                TextButton(onClick = { onExit(visit) }, enabled = !state.busy) { Text("Salida") }
                            }
                        }
                    }
                    if (scanned.canRegister && scanned.linkableVisits.orEmpty().isNotEmpty()) {
                        Text("O vincular un visitante que ya estaba registrado:", style = MaterialTheme.typography.titleSmall)
                        scanned.linkableVisits.orEmpty().forEach { visit ->
                            TextButton(
                                enabled = !state.busy,
                                onClick = { onLinkVisit(visit) }
                            ) { Text("${visit.visitorName} · vincular e ingresar") }
                        }
                    }
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Códigos QR del residente (HU-027 y HU-033)
// ---------------------------------------------------------------------------

@Composable
fun ResidentQrSection(
    modifier: Modifier,
    state: VisitsUiState,
    onMessage: (String) -> Unit,
    onCreate: (request: CreateVisitQrPassRequest, onSuccess: () -> Unit) -> Unit,
    onSelect: (VisitQrPass?) -> Unit,
    onRevoke: (VisitQrPass) -> Unit,
    onRename: (VisitQrPass, String) -> Unit = { _, _ -> },
    onReactivate: (VisitQrPass) -> Unit = {},
    onArchive: (VisitQrPass, Boolean) -> Unit = { _, _ -> },
    onShowArchived: (Boolean) -> Unit = {}
) {
    val context = LocalContext.current
    var qrLabel by rememberSaveable { mutableStateOf("") }
    var renaming by remember { mutableStateOf<VisitQrPass?>(null) }
    var renameText by remember { mutableStateOf("") }
    var reactivating by remember { mutableStateOf<VisitQrPass?>(null) }
    var startDate by rememberSaveable { mutableStateOf(dayText(0)) }
    var endDate by rememberSaveable { mutableStateOf(dayText(0)) }
    // Una fila por persona: nombre y apellido, y su documento (los dos obligatorios). Máximo 5.
    val people = remember { mutableStateListOf(QrVisitorRow()) }
    // ¿Vienen en vehículo? Si sí: tipo, placa (obligatoria) y, si se quiere, marca y color.
    var withVehicle by rememberSaveable { mutableStateOf(false) }
    var vehicleType by rememberSaveable { mutableStateOf("carro") }
    var plate by rememberSaveable { mutableStateOf("") }
    var brand by rememberSaveable { mutableStateOf("") }
    var color by rememberSaveable { mutableStateOf("") }
    var attempted by rememberSaveable { mutableStateOf(false) }
    var shareError by remember { mutableStateOf<String?>(null) }
    val active = state.activeQrPass
    val activeBitmap = rememberQrBitmap(active?.qrData)

    Column(
        modifier = modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        DomuxCard(Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text("Código QR para visitas", style = MaterialTheme.typography.titleMedium)
                Text("Hasta $QR_MAX_PEOPLE personas por QR y 30 días de vigencia. La portería verifica el nombre y el documento de cada una.")
                OutlinedTextField(
                    value = qrLabel,
                    onValueChange = { qrLabel = it.take(60) },
                    label = { Text("Nombre del QR (opcional)") },
                    supportingText = { Text("Para reconocerlo después, por ejemplo «Fiesta de Ana».") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                DatePickerField("Válido desde", startDate, { startDate = it }, allowPastDates = false)
                DatePickerField("Válido hasta", endDate, { endDate = it }, allowPastDates = false)
                people.forEachIndexed { index, row ->
                    Text("Persona ${index + 1}", style = MaterialTheme.typography.labelLarge)
                    OutlinedTextField(
                        value = row.name,
                        onValueChange = { people[index] = row.copy(name = it.take(120)) },
                        label = { Text("Nombre y apellido *") },
                        isError = attempted && qrNameProblem(row.name) != null,
                        supportingText = { if (attempted) qrNameProblem(row.name)?.let { Text(it) } },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(
                        value = row.document,
                        onValueChange = { people[index] = row.copy(document = it.take(15)) },
                        label = { Text("Documento *") },
                        isError = attempted && qrDocumentProblem(row.document) != null,
                        supportingText = {
                            Text(if (attempted) qrDocumentProblem(row.document) ?: "" else "Cédula, tarjeta de identidad o pasaporte")
                        },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    if (people.size > 1) {
                        TextButton(onClick = { people.removeAt(index) }) { Text("Quitar a la persona ${index + 1}") }
                    }
                }
                if (people.size < QR_MAX_PEOPLE) {
                    TextButton(onClick = { people.add(QrVisitorRow()) }) { Text("Agregar otra persona") }
                }
                FilterChip(
                    selected = withVehicle,
                    onClick = { withVehicle = !withVehicle },
                    label = { Text(if (withVehicle) "Vienen en vehículo: sí" else "¿Vienen en vehículo? Toca si es así") }
                )
                if (withVehicle) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        FilterChip(selected = vehicleType == "carro", onClick = { vehicleType = "carro" }, label = { Text("Carro") })
                        FilterChip(selected = vehicleType == "moto", onClick = { vehicleType = "moto" }, label = { Text("Moto") })
                    }
                    OutlinedTextField(
                        value = plate,
                        onValueChange = { plate = it.uppercase().filter { ch -> ch.isLetterOrDigit() }.take(7) },
                        label = { Text("Placa *") },
                        supportingText = { Text("Como ABC123 (carro) o ABC12D (moto)") },
                        isError = attempted && plate.length < 5,
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(brand, { brand = it.take(40) }, label = { Text("Marca (opcional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(color, { color = it.take(30) }, label = { Text("Color (opcional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                }
                Button(
                    onClick = {
                        attempted = true
                        val problem = people.firstNotNullOfOrNull { qrNameProblem(it.name) ?: qrDocumentProblem(it.document) }
                            ?: if (withVehicle && plate.length < 5) "escribe la placa del vehículo" else null
                        if (problem != null) {
                            onMessage("Revisa los datos de las personas: $problem")
                        } else {
                            val request = CreateVisitQrPassRequest(
                                label = qrLabel.trim().ifEmpty { null },
                                validFrom = startDate,
                                validUntil = endDate,
                                maxPeople = people.size,
                                visitors = people.map { QrVisitor(it.name.trim(), cleanDocument(it.document)) },
                                vehicle = if (withVehicle) {
                                    QrVehicle(vehicleType, plate, brand.trim().ifBlank { null }, color.trim().ifBlank { null })
                                } else null
                            )
                            onCreate(request) {
                                qrLabel = ""
                                people.clear()
                                people.add(QrVisitorRow())
                                withVehicle = false; plate = ""; brand = ""; color = ""
                                attempted = false
                            }
                        }
                    },
                    enabled = !state.busy,
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Crear QR") }
            }
        }

        if (state.qrPasses.isNotEmpty() || state.showQrArchived || state.qrArchived.isNotEmpty()) {
            DomuxCard(Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text("Mis códigos QR", style = MaterialTheme.typography.titleMedium)
                    state.qrPasses.forEach { pass ->
                        QrPassRow(
                            pass = pass,
                            busy = state.busy,
                            onOpen = {
                                shareError = null
                                onSelect(pass)
                            },
                            onRevoke = { onRevoke(pass) },
                            onReactivate = { reactivating = pass },
                            onArchive = { onArchive(pass, true) },
                            onRename = {
                                renameText = pass.label.orEmpty()
                                renaming = pass
                            }
                        )
                    }
                    TextButton(onClick = { onShowArchived(!state.showQrArchived) }) {
                        Text(if (state.showQrArchived) "Ocultar archivados" else "Ver archivados")
                    }
                    if (state.showQrArchived) {
                        if (state.qrArchived.isEmpty()) {
                            Text("No tienes QR archivados.", style = MaterialTheme.typography.bodyMedium)
                        }
                        state.qrArchived.forEach { pass ->
                            QrPassRow(
                                pass = pass,
                                busy = state.busy,
                                onOpen = {
                                    shareError = null
                                    onSelect(pass)
                                },
                                onRevoke = {},
                                onReactivate = { reactivating = pass },
                                onArchive = { onArchive(pass, false) },
                                onRename = {
                                    renameText = pass.label.orEmpty()
                                    renaming = pass
                                }
                            )
                        }
                    }
                }
            }
        }

        if (active != null) {
            DomuxCard(Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    active.label?.takeIf { it.isNotBlank() }?.let { Text(it, style = MaterialTheme.typography.titleMedium) }
                    val usable = active.status == "vigente" || active.status == "por_empezar" || (active.status == null && !active.revoked)
                    Text(
                        if (usable) "Código ${qrStatusText(active.status).lowercase()} · ${active.remainingPeople} cupos disponibles"
                        else "Código ${qrStatusText(active.status, active.revoked).lowercase()}",
                        style = MaterialTheme.typography.titleSmall
                    )
                    Text("Válido del ${active.validFrom} al ${active.validUntil}")
                    active.vehicle?.let { Text("Vehículo: ${it.describe()}") }
                    // Las personas de este QR y si ya entraron o salieron.
                    val activePeople = active.people.orEmpty()
                    if (activePeople.isNotEmpty()) {
                        Text("Personas de este QR", style = MaterialTheme.typography.titleSmall)
                        activePeople.forEach { person ->
                            Text(
                                person.name + " · " + when (person.status) {
                                    "dentro" -> "está dentro"
                                    "salio" -> "ya salió"
                                    else -> "todavía no llega"
                                },
                                style = MaterialTheme.typography.bodyMedium
                            )
                        }
                    }
                    if (usable) QrImage(activeBitmap, "Código QR de visitas")
                    shareError?.let {
                        Text("⚠ $it", color = DomuxColor.Bad, style = MaterialTheme.typography.bodySmall)
                    }
                    if (usable) {
                        Button(
                            onClick = {
                                shareError = if (activeBitmap == null) {
                                    "No se pudo generar la imagen del QR."
                                } else {
                                    shareQrImage(
                                        context, activeBitmap, "Compartir QR de visitas",
                                        "Este es mi código QR para entrar a la unidad. Válido del " +
                                            "${active.validFrom} al ${active.validUntil}. Muéstralo al guardia en la portería."
                                    )
                                }
                            },
                            modifier = Modifier.fillMaxWidth()
                        ) { Text("Compartir QR") }
                    }
                }
            }
        }
        renaming?.let { target ->
            AlertDialog(
                onDismissRequest = { renaming = null },
                title = { Text("Nombre del QR") },
                text = {
                    OutlinedTextField(
                        value = renameText,
                        onValueChange = { renameText = it.take(60) },
                        label = { Text("Nombre (déjalo vacío para quitarlo)") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                },
                confirmButton = {
                    TextButton(onClick = {
                        onRename(target, renameText)
                        renaming = null
                    }) { Text("Guardar") }
                },
                dismissButton = { TextButton(onClick = { renaming = null }) { Text("Cancelar") } }
            )
        }
        reactivating?.let { target ->
            AlertDialog(
                onDismissRequest = { reactivating = null },
                title = { Text("Reactivar este QR") },
                text = {
                    Text(
                        if (target.status == "vencido") {
                            "El QR vuelve a servir desde hoy y dura lo mismo que antes. Conserva a las personas que ya tenía."
                        } else {
                            "El QR vuelve a servir con las mismas fechas y las mismas personas."
                        }
                    )
                },
                confirmButton = {
                    TextButton(onClick = {
                        onReactivate(target)
                        reactivating = null
                    }) { Text("Reactivar") }
                },
                dismissButton = { TextButton(onClick = { reactivating = null }) { Text("Cancelar") } }
            )
        }
    }
}

/** Una fila de la lista de QR del residente con lo que se puede hacer según su estado. */
@Composable
private fun QrPassRow(
    pass: VisitQrPass,
    busy: Boolean,
    onOpen: () -> Unit,
    onRevoke: () -> Unit,
    onReactivate: () -> Unit,
    onArchive: () -> Unit,
    onRename: () -> Unit
) {
    val usable = pass.status == "vigente" || pass.status == "por_empezar" || (pass.status == null && !pass.revoked)
    Column(modifier = Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        TextButton(onClick = onOpen, modifier = Modifier.fillMaxWidth()) {
            Text(
                (pass.label?.takeIf { it.isNotBlank() }?.let { "$it · " }.orEmpty()) +
                    "${pass.validFrom} a ${pass.validUntil} · ${pass.registeredPeople}/${pass.maxPeople} · " +
                    qrStatusText(pass.status, pass.revoked).lowercase(),
                modifier = Modifier.fillMaxWidth()
            )
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            TextButton(onClick = onRename, enabled = !busy) { Text("Nombre") }
            if (usable) {
                TextButton(onClick = onRevoke, enabled = !busy) { Text("Revocar") }
            } else {
                TextButton(onClick = onReactivate, enabled = !busy) { Text("Reactivar") }
                TextButton(onClick = onArchive, enabled = !busy) { Text(if (pass.archived) "Sacar del archivo" else "Archivar") }
            }
        }
    }
}

/** Una persona del QR mientras el residente la escribe. */
data class QrVisitorRow(val name: String = "", val document: String = "")

/** Máximo de personas por QR (la regla de la unidad; el servidor tiene la última palabra). */
const val QR_MAX_PEOPLE = 5

private val qrNameLetters = Regex("^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' .-]+$")
private val qrDocument = Regex("^[A-Za-z0-9]{5,15}$")

fun cleanDocument(text: String): String = text.filterNot { it.isWhitespace() || it == '.' || it == '-' }.uppercase()

/** Qué le falta al nombre de una persona del QR, o null si está bien. */
fun qrNameProblem(name: String): String? {
    val clean = name.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
    return when {
        clean.size < 2 -> "escribe nombre y apellido"
        !qrNameLetters.matches(name.trim()) -> "el nombre solo lleva letras"
        else -> null
    }
}

/** Qué le falta al documento, o null si está bien. */
fun qrDocumentProblem(document: String): String? =
    if (qrDocument.matches(cleanDocument(document))) null else "el documento debe tener de 5 a 15 letras o números"


/**
 * Registro guiado por llamada: cuando el residente no responde en la app, el guardia llama al
 * apartamento (citófono o teléfono de la portería), pregunta y marca lo que le dijeron.
 */
@Composable
private fun CallGuide(visit: Visit, busy: Boolean, onAuthorize: () -> Unit, onReject: () -> Unit) {
    val context = LocalContext.current
    val phone = callablePhone(visit)
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text("¿El residente no responde en la app?", style = MaterialTheme.typography.labelLarge)
        Text(
            "1. Llama a ${visit.apartment ?: "el apartamento"} por el citófono o el teléfono de la portería.\n" +
                "2. Pregunta si deja entrar a ${visit.visitorName}.\n" +
                "3. Marca lo que te respondió:",
            style = MaterialTheme.typography.bodySmall
        )
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Button(onClick = onAuthorize, enabled = !busy) { Text("Sí autorizó") }
            TextButton(onClick = onReject, enabled = !busy) { Text("No autorizó") }
            // Abre el marcador con el número del residente; no llama sola y no pide permiso de llamadas.
            OutlinedButton(
                onClick = { phone?.let { dialPortal(context, it) } },
                enabled = phone != null
            ) { Text("Llamar") }
        }
        if (phone == null) {
            Text(
                "Este residente no tiene teléfono registrado. Usa el citófono o el teléfono de la portería.",
                style = MaterialTheme.typography.bodySmall
            )
        }
    }
}

/** El teléfono al que se puede llamar para esta visita, o null si el residente no dejó uno. */
fun callablePhone(visit: Visit): String? =
    visit.residentPhone?.takeIf { phone -> phone.any { it.isDigit() } }
