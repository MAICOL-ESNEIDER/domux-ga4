@file:OptIn(ExperimentalLayoutApi::class)

package com.dracknoval.domux

import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavController
import com.dracknoval.domux.data.RegisterVehicleEntryRequest
import com.dracknoval.domux.data.ResidentVehicleItem
import com.dracknoval.domux.data.Session
import com.dracknoval.domux.data.Visit
import com.dracknoval.domux.data.VisitorSpotItem
import com.dracknoval.domux.data.VisitorVehicleEntryData
import kotlinx.coroutines.delay

/** Un texto de placa limpio: mayúsculas, sin espacios ni guiones, máximo 7 caracteres. */
private fun cleanPlate(text: String): String =
    text.uppercase().filter { it.isLetterOrDigit() }.take(7)

/**
 * Portería vehicular (HU-035 a HU-041): tablero de parqueaderos de visitantes, entrada y salida de
 * sus vehículos, movimientos de vehículos de residentes e historial. El guardia registra; la
 * administración consulta. La pantalla solo dibuja lo que le da [VehiclesViewModel].
 */
@Composable
fun VehiclesScreen(
    navController: NavController,
    // Lo que piden los atajos del buscador y de «+ Nuevo»: la pestaña por su nombre y, en
    // «Residentes», la placa que ya viene puesta en la caja.
    initialTab: String = "",
    initialSearch: String = "",
    viewModel: VehiclesViewModel = viewModel()
) {
    val state by viewModel.state.collectAsState()
    val isGuard = Session.isGuard
    val tabs = if (isGuard) {
        listOf("Parqueaderos", "Registrar entrada", "Residentes", "Historial")
    } else {
        listOf("Parqueaderos", "Residentes", "Historial")
    }
    val wantedTab = when (initialTab) {
        "parqueaderos" -> "Parqueaderos"
        "registrar-entrada" -> "Registrar entrada"
        "residentes" -> "Residentes"
        "historial" -> "Historial"
        else -> ""
    }
    var selectedTab by remember { mutableIntStateOf(tabs.indexOf(wantedTab).coerceAtLeast(0)) }
    val tab = selectedTab.coerceIn(tabs.indices)
    var pendingExit by remember { mutableStateOf<VisitorVehicleEntryData?>(null) }
    // Lo que se lleva al formulario de entrada: la placa que no era de un residente o el parqueadero que se tocó.
    var prefillPlate by remember { mutableStateOf("") }
    var prefillSpot by remember { mutableIntStateOf(0) }
    val entryTab = tabs.indexOf("Registrar entrada")

    DomuxScreenScaffold(title = "Vehículos", navController = navController) { scaffoldPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(scaffoldPadding)
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            DomuxSectionTabs(tabs, tab) { selectedTab = it }
            if (state.message.isNotBlank()) {
                DomuxMessageBanner(state.message, state.messageIsError) { viewModel.dismissMessage() }
            }
            if (state.boardLoading || state.entriesLoading || state.residentLoading) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }
            when (tabs[tab]) {
                "Parqueaderos" -> SpotBoardSection(
                    modifier = Modifier.weight(1f),
                    state = state,
                    isGuard = isGuard,
                    onRefresh = { viewModel.refreshBoard() },
                    onQuietRefresh = { viewModel.refreshQuietly() },
                    onExit = { pendingExit = it },
                    // Tocar un parqueadero libre lleva al formulario con ese parqueadero ya elegido.
                    onAssign = { spot ->
                        if (entryTab >= 0) {
                            prefillSpot = spot.id
                            selectedTab = entryTab
                        }
                    }
                )

                "Registrar entrada" -> VehicleEntrySection(
                    modifier = Modifier.weight(1f),
                    state = state,
                    onPlateTyped = { viewModel.lookupPlate(it) },
                    onRegisterVehicle = { viewModel.registerEntry(it) },
                    onRegisterArrival = { request, done -> viewModel.registerArrival(request, done) },
                    onMovement = { vehicle, type, driver -> viewModel.registerResidentMovement(vehicle, type, driver) },
                    onExit = { pendingExit = it },
                    onMessage = { viewModel.showNotice(it) },
                    initialPlate = prefillPlate,
                    initialSpotId = prefillSpot
                )

                "Residentes" -> ResidentVehiclesSection(
                    modifier = Modifier.weight(1f),
                    state = state,
                    isGuard = isGuard,
                    onSearch = { viewModel.searchResidentVehicles(it) },
                    onMovement = { vehicle, type -> viewModel.registerResidentMovement(vehicle, type) },
                    onRegisterAsVisitor = { plate ->
                        if (entryTab >= 0) {
                            prefillPlate = plate
                            selectedTab = entryTab
                        }
                    },
                    onOpened = { viewModel.refreshResidentCounts() },
                    initialText = initialSearch
                )

                else -> VehicleHistorySection(
                    modifier = Modifier.weight(1f),
                    state = state,
                    isGuard = isGuard,
                    onFilter = { inside, overdue -> viewModel.setEntriesFilter(inside, overdue) },
                    onPlate = { viewModel.setEntriesPlate(it) },
                    onRefresh = { viewModel.refreshEntries() },
                    onQuietRefresh = { viewModel.refreshQuietly() },
                    onLoadMore = { viewModel.loadMoreEntries() },
                    onExit = { pendingExit = it }
                )
            }
        }
    }

    pendingExit?.let { entry ->
        DomuxConfirmDialog(
            title = "Registrar salida del vehículo",
            message = "¿Registrar la salida del vehículo ${entry.plate}?" +
                (entry.spotCode?.let { " El parqueadero $it quedará libre." } ?: ""),
            confirmLabel = "Registrar salida",
            onConfirm = {
                pendingExit = null
                viewModel.registerExit(entry)
            },
            onDismiss = { pendingExit = null }
        )
    }

    // El parqueadero elegido ya estaba ocupado o no quedan libres (HU-039).
    state.spotConflict?.let { conflict ->
        val suggested = conflict.suggestedSpot
        AlertDialog(
            onDismissRequest = { viewModel.dismissConflict() },
            title = { Text("Parqueadero no disponible") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(conflict.message)
                    if (suggested != null) {
                        TextButton(enabled = !state.busy, onClick = { viewModel.retryWithoutSpot() }) {
                            Text("Registrar sin parqueadero")
                        }
                    }
                }
            },
            confirmButton = {
                if (suggested != null) {
                    TextButton(enabled = !state.busy, onClick = { viewModel.retryWithSuggestedSpot() }) {
                        Text("Usar el ${suggested.code}")
                    }
                } else {
                    TextButton(enabled = !state.busy, onClick = { viewModel.retryWithoutSpot() }) {
                        Text("Registrar sin parqueadero")
                    }
                }
            },
            dismissButton = { TextButton(onClick = { viewModel.dismissConflict() }) { Text("Cancelar") } }
        )
    }
}

// ---------------------------------------------------------------------------
// Tablero de parqueaderos (HU-037)
// ---------------------------------------------------------------------------

@Composable
private fun SpotBoardSection(
    modifier: Modifier,
    state: VehiclesUiState,
    isGuard: Boolean,
    onRefresh: () -> Unit,
    onQuietRefresh: () -> Unit,
    onExit: (VisitorVehicleEntryData) -> Unit,
    onAssign: (VisitorSpotItem) -> Unit = {}
) {
    val board = state.board
    // El ícono de recargar de la barra de arriba vuelve a pedir el tablero de parqueaderos.
    OnScreenRefresh(onRefresh)
    // Se pone al día sola, en silencio (ver ScreenRefresh).
    OnScreenAutoRefresh(onQuietRefresh)
    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        // Deja libre abajo el sitio del botón redondo «+ Nuevo».
        contentPadding = PaddingValues(bottom = 80.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        item {
            DomuxCard(Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Text("Parqueaderos de visitantes", style = MaterialTheme.typography.titleMedium)
                    if (board == null) {
                        Text(if (state.boardLoading) "Cargando parqueaderos..." else "No se pudo cargar el tablero.")
                    } else {
                        Text("Libres: ${board.free} · Ocupados: ${board.occupied} · Total: ${board.total}")
                        if (board.overdue > 0) {
                            DomuxStatusBadge(
                                "${board.overdue} vehículo(s) con más de ${board.maxDays} días",
                                DomuxBadgeTone.ALERT
                            )
                        }
                        val suggested = board.spots.orEmpty().firstOrNull { it.id == board.suggestedSpotId }
                        if (suggested != null) {
                            Text("Sugerido para el próximo vehículo: ${suggested.code}")
                        } else if (board.total > 0) {
                            Text("No quedan parqueaderos libres.")
                        }
                    }
                }
            }
        }
        if (board != null) {
            if (board.total == 0) {
                item {
                    Text("Aún no hay parqueaderos de visitantes. El administrador los crea en Estructura.")
                }
            }
            items(board.spots.orEmpty(), key = { "spot-${it.id}" }) { spot ->
                SpotCard(spot, board.suggestedSpotId == spot.id, isGuard, state.busy, onExit, onAssign)
            }
            val withoutSpot = board.withoutSpot.orEmpty()
            if (withoutSpot.isNotEmpty()) {
                item {
                    Text(
                        "Vehículos adentro sin parqueadero",
                        style = MaterialTheme.typography.titleSmall,
                        modifier = Modifier.padding(top = 6.dp)
                    )
                }
                items(withoutSpot, key = { "no-spot-${it.id}" }) { entry ->
                    VehicleEntryCard(entry, isGuard, state.busy, onExit)
                }
            }
        }
    }
}

@Composable
private fun SpotCard(
    spot: VisitorSpotItem,
    suggested: Boolean,
    isGuard: Boolean,
    busy: Boolean,
    onExit: (VisitorVehicleEntryData) -> Unit,
    onAssign: (VisitorSpotItem) -> Unit = {}
) {
    val entry = spot.entry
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
                    "Parqueadero ${spot.code}",
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.weight(1f)
                )
                when {
                    entry != null && entry.isOverdue -> DomuxStatusBadge("Vencido", DomuxBadgeTone.ALERT)
                    spot.isOccupied -> DomuxStatusBadge("Ocupado", DomuxBadgeTone.PROGRESS)
                    else -> DomuxStatusBadge("Libre", DomuxBadgeTone.SUCCESS)
                }
            }
            spot.location?.takeIf { it.isNotBlank() }?.let {
                Text(it, style = MaterialTheme.typography.bodySmall)
            }
            if (spot.forMotos) {
                Text(
                    "Para motos: ${spot.motosInside ?: 0} de ${spot.motosCapacity ?: "?"} adentro.",
                    style = MaterialTheme.typography.bodySmall
                )
            }
            if (!spot.isOccupied && suggested) {
                Text("Es el que se sugiere al próximo vehículo.", style = MaterialTheme.typography.bodySmall)
            }
            // Un parqueadero libre se toca para asignárselo a un vehículo que llega.
            if (!spot.isOccupied && isGuard) {
                OutlinedButton(
                    onClick = { onAssign(spot) },
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                ) { Text("Asignar a un vehículo que llega") }
            }
            if (entry != null) {
                VehicleEntryDetails(entry, showSpot = false)
                if (isGuard) {
                    TextButton(onClick = { onExit(entry) }, enabled = !busy) { Text("Registrar salida") }
                }
            }
        }
    }
}

/** Las líneas de una entrada de vehículo: placa, visita, apartamento y cuánto lleva adentro. */
@Composable
internal fun VehicleEntryDetails(entry: VisitorVehicleEntryData, showSpot: Boolean) {
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Text("Placa ${entry.plate}", style = MaterialTheme.typography.titleSmall)
        Text("Visita: ${entry.visitorName.orEmpty()} · ${entry.residentName.orEmpty()} · ${entry.apartment.orEmpty()}")
        if (showSpot) {
            Text(
                if (entry.spotCode != null) {
                    "Parqueadero: ${entry.spotCode}" + (entry.spotLocation?.let { " ($it)" } ?: "")
                } else {
                    "Sin parqueadero"
                }
            )
        }
        Text("Entró: ${whenText(entry.enteredAt)}")
        if (entry.exitedAt != null) {
            Text("Salió: ${whenText(entry.exitedAt)} · estuvo ${durationText(entry.parkedMinutes)}")
        } else {
            Text("Lleva adentro: ${durationText(entry.parkedMinutes)} (máximo ${entry.maxDays} días)")
        }
    }
}

@Composable
private fun VehicleEntryCard(
    entry: VisitorVehicleEntryData,
    isGuard: Boolean,
    busy: Boolean,
    onExit: (VisitorVehicleEntryData) -> Unit
) {
    DomuxCard(Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(5.dp)
        ) {
            when {
                !entry.isInside -> DomuxStatusBadge("Salió", DomuxBadgeTone.SUCCESS)
                entry.isOverdue -> DomuxStatusBadge("Pasó los ${entry.maxDays} días", DomuxBadgeTone.ALERT)
                else -> DomuxStatusBadge("Adentro", DomuxBadgeTone.PROGRESS)
            }
            VehicleEntryDetails(entry, showSpot = true)
            if (isGuard && entry.isInside) {
                TextButton(onClick = { onExit(entry) }, enabled = !busy) { Text("Registrar salida") }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Entrada de un vehículo visitante (HU-035, HU-036 y HU-039)
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Vehículos de residentes (HU-040)
// ---------------------------------------------------------------------------

@Composable
private fun ResidentVehiclesSection(
    modifier: Modifier,
    state: VehiclesUiState,
    isGuard: Boolean,
    onSearch: (String) -> Unit,
    onMovement: (ResidentVehicleItem, String) -> Unit,
    onRegisterAsVisitor: (String) -> Unit = {},
    onOpened: () -> Unit = {},
    initialText: String = ""
) {
    var text by rememberSaveable { mutableStateOf(cleanPlate(initialText)) }
    LaunchedEffect(Unit) { onOpened() }
    val canSearch = text.trim().length >= VehiclesViewModel.MIN_PLATE_SEARCH
    // Con menos de 2 caracteres no se muestran resultados viejos de una búsqueda anterior.
    val shown = if (canSearch) state.residentVehicles else emptyList<ResidentVehicleItem>()
    // Se busca sola cuando hay al menos 2 caracteres y la persona deja de escribir.
    LaunchedEffect(text) {
        if (canSearch) {
            delay(400)
            onSearch(text)
        }
    }
    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        state.residentCounts?.let { counts ->
            Text(
                "Adentro: ${counts.inside} · Afuera: ${counts.outside} · Total: ${counts.total}",
                style = MaterialTheme.typography.titleSmall
            )
        }
        OutlinedTextField(
            value = text,
            onValueChange = { text = cleanPlate(it) },
            label = { Text("Placa del vehículo del residente") },
            supportingText = { Text("Escribe al menos 2 caracteres. Basta con una parte de la placa.") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            // Deja libre abajo el sitio del botón redondo «+ Nuevo».
            contentPadding = PaddingValues(bottom = 80.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            if (shown.isEmpty()) {
                item {
                    Text(
                        when {
                            !canSearch -> "Escribe la placa para buscar el vehículo de un residente."
                            state.residentLoading -> "Buscando..."
                            state.residentSearched -> "No hay vehículos de residentes con esa placa."
                            else -> "Buscando..."
                        }
                    )
                }
                // La placa no es de un residente: casi seguro es de una visita; se pasa al registro de visitantes.
                if (isGuard && canSearch && state.residentSearched && !state.residentLoading && text.length >= 5) {
                    item {
                        Button(
                            onClick = { onRegisterAsVisitor(text) },
                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                        ) { Text("Registrar $text como visitante") }
                    }
                }
            }
            items(shown, key = { "resident-vehicle-${it.id}" }) { vehicle ->
                ResidentVehicleCard(vehicle, isGuard, state.busy, onMovement)
            }
        }
    }
}

@Composable
private fun ResidentVehicleCard(
    vehicle: ResidentVehicleItem,
    isGuard: Boolean,
    busy: Boolean,
    onMovement: (ResidentVehicleItem, String) -> Unit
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
                Text(vehicle.plate, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                DomuxStatusBadge(
                    if (vehicle.isInside) "Adentro" else "Afuera",
                    if (vehicle.isInside) DomuxBadgeTone.PROGRESS else DomuxBadgeTone.SUCCESS
                )
            }
            Text(
                listOf(vehicle.type, vehicle.makeModel, vehicle.year.takeIf { it > 0 }?.toString(), vehicle.color)
                    .filter { !it.isNullOrBlank() }
                    .joinToString(" · ")
            )
            Text("Propietario: ${vehicle.registeredOwner} · ${vehicle.apartment.orEmpty()}")
            Text(
                if (vehicle.lastMovementType != null) {
                    "Último movimiento: ${vehicle.lastMovementType} · ${vehicle.lastMovementAt.orEmpty()}"
                } else {
                    "Sin movimientos registrados"
                },
                style = MaterialTheme.typography.bodySmall
            )
            if (isGuard) {
                // Un solo botón: si está afuera, entra; si está adentro, sale. Para corregir un error hay otro más pequeño.
                val next = if (vehicle.isInside) "salida" else "entrada"
                val other = if (vehicle.isInside) "entrada" else "salida"
                Button(
                    onClick = { onMovement(vehicle, next) },
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                ) { Text(if (vehicle.isInside) "Registrar salida" else "Registrar entrada") }
                TextButton(onClick = { onMovement(vehicle, other) }, enabled = !busy) {
                    Text("Por error: registrar $other")
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Historial de entradas (HU-041)
// ---------------------------------------------------------------------------

@Composable
private fun VehicleHistorySection(
    modifier: Modifier,
    state: VehiclesUiState,
    isGuard: Boolean,
    onFilter: (insideOnly: Boolean, overdueOnly: Boolean) -> Unit,
    onPlate: (String) -> Unit,
    onRefresh: () -> Unit,
    onQuietRefresh: () -> Unit,
    onLoadMore: () -> Unit,
    onExit: (VisitorVehicleEntryData) -> Unit
) {
    var plate by rememberSaveable { mutableStateOf("") }
    LaunchedEffect(plate) {
        if (plate.isNotBlank()) delay(300)
        onPlate(plate)
    }
    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        // El buscador por placa con el botón «Filtros»: la situación del vehículo se elige en la hoja.
        val activeFilters = buildList {
            if (state.entriesOverdueOnly) {
                add(DomuxActiveFilter("Pasaron el tiempo máximo") { onFilter(false, false) })
            } else if (state.entriesInsideOnly) {
                add(DomuxActiveFilter("Adentro") { onFilter(false, false) })
            }
        }
        DomuxSearchFilterBar(
            active = activeFilters,
            onClearFilters = { onFilter(false, false) },
            search = plate,
            onSearch = { plate = cleanPlate(it) },
            searchLabel = "Buscar por placa",
            searchHint = "Por ejemplo, ABC123",
            sheetTitle = "Filtros de vehículos"
        ) {
            DomuxFilterGroup("Situación") {
                DomuxFilterOption("Todos", !state.entriesInsideOnly && !state.entriesOverdueOnly) {
                    onFilter(false, false)
                }
                DomuxFilterOption("Adentro", state.entriesInsideOnly && !state.entriesOverdueOnly) {
                    onFilter(true, false)
                }
                DomuxFilterOption("Pasaron el tiempo máximo", state.entriesOverdueOnly) { onFilter(false, true) }
            }
        }
        // El ícono de recargar de la barra de arriba vuelve a pedir el historial.
        OnScreenRefresh(onRefresh)
        OnScreenAutoRefresh(onQuietRefresh)
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            // Deja libre abajo el sitio del botón redondo «+ Nuevo».
            contentPadding = PaddingValues(bottom = 80.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            if (state.entries.isEmpty()) {
                item {
                    Text(
                        if (state.entriesLoading) "Cargando historial..."
                        else "No hay entradas de vehículos con esos filtros."
                    )
                }
            }
            items(state.entries, key = { "entry-${it.id}" }) { entry ->
                VehicleEntryCard(entry, isGuard, state.busy, onExit)
            }
            if (state.entriesPage.page < state.entriesPage.totalPages) {
                item {
                    TextButton(
                        onClick = onLoadMore,
                        enabled = !state.entriesLoadingMore,
                        modifier = Modifier.fillMaxWidth()
                    ) { Text(if (state.entriesLoadingMore) "Cargando..." else "Ver más entradas") }
                }
            }
        }
    }
}
