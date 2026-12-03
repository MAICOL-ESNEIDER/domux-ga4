@file:OptIn(ExperimentalLayoutApi::class)

package com.dracknoval.domux

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.dracknoval.domux.data.ArrivalPerson
import com.dracknoval.domux.data.PlateDriver
import com.dracknoval.domux.data.PlateLookup
import com.dracknoval.domux.data.RegisterArrivalRequest
import com.dracknoval.domux.data.RegisterVehicleEntryRequest
import com.dracknoval.domux.data.ResidentSummary
import com.dracknoval.domux.data.ResidentVehicleItem
import com.dracknoval.domux.data.VisitorVehicleEntryData
import com.dracknoval.domux.data.WaitingVisitor
import com.dracknoval.domux.ui.theme.DomuxColor
import kotlinx.coroutines.delay

// Opciones del parqueadero al registrar una entrada. Los parqueaderos reales tienen id desde 1.
internal const val AUTO_SPOT = 0
internal const val NO_SPOT = -1

/** Cuántas personas se pueden registrar de una vez en el mismo vehículo (igual que en el servidor). */
const val MAX_PEOPLE_PER_VEHICLE = 8

/** La placa escrita, limpia: mayúsculas, sin espacios ni guiones y con el largo de una placa. */
fun plateTyped(text: String): String =
    text.uppercase().filter { it.isLetterOrDigit() }.take(VehiclesViewModel.PLATE_LENGTH)

/** Una persona del formulario de visitantes: su nombre y si dio su documento. */
private data class PersonDraft(
    val name: String = "",
    val documentChoice: String = "",
    val document: String = ""
)

/**
 * Registrar entrada por placa. El guardia escribe la placa y la app la busca sola:
 * - de un residente: sale la lista de residentes de ese apartamento, se elige quién conduce y se marca «Entró» o «Salió»;
 * - de visitantes que ya están adentro o esperando: se sigue con ellos (salida, autorización, entrada);
 * - nueva: se registra a uno o varios visitantes con el mismo vehículo y el mismo parqueadero.
 */
@Composable
fun VehicleEntrySection(
    modifier: Modifier,
    state: VehiclesUiState,
    onPlateTyped: (String) -> Unit,
    onRegisterVehicle: (RegisterVehicleEntryRequest) -> Unit,
    onRegisterArrival: (RegisterArrivalRequest, () -> Unit) -> Unit,
    onMovement: (ResidentVehicleItem, String, Int?) -> Unit,
    onExit: (VisitorVehicleEntryData) -> Unit,
    onMessage: (String) -> Unit,
    // La placa o el parqueadero que traen de otra pestaña (vacío / 0 si no traen nada).
    initialPlate: String = "",
    initialSpotId: Int = 0
) {
    var plate by rememberSaveable { mutableStateOf(plateTyped(initialPlate)) }
    // AUTO_SPOT = el primero libre; NO_SPOT = sin parqueadero; otro valor = id del parqueadero elegido.
    var spotChoice by rememberSaveable { mutableStateOf(AUTO_SPOT) }
    var vehicleType by rememberSaveable { mutableStateOf("carro") }
    // 0 = todavía no se eligió quién conduce.
    var driverId by rememberSaveable { mutableStateOf(0) }
    var resident by remember { mutableStateOf<ResidentSummary?>(null) }
    val people = remember { mutableStateListOf(PersonDraft()) }
    var attempted by rememberSaveable { mutableStateOf(false) }
    var handled by rememberSaveable { mutableStateOf(state.entryRegistrations) }

    LaunchedEffect(initialPlate) { if (initialPlate.isNotBlank()) plate = plateTyped(initialPlate) }
    LaunchedEffect(initialSpotId) { if (initialSpotId > 0) spotChoice = initialSpotId }
    // La app busca la placa en cuanto está completa, con una pausa corta para no consultar en cada letra.
    LaunchedEffect(plate) {
        if (plate.length >= VehiclesViewModel.PLATE_LENGTH) delay(300)
        onPlateTyped(plate)
    }
    val lookup = state.plateLookup?.takeIf { it.plate == plate }
    // Si la placa ya había entrado, se llena sola el tipo de vehículo.
    LaunchedEffect(lookup?.known) { lookup?.known?.let { vehicleType = it.vehicleType } }
    // Cada vez que cambia la placa o el vehículo cambia de adentro a afuera, hay que elegir de nuevo quién conduce.
    LaunchedEffect(plate, lookup?.vehicle?.isInside) { driverId = 0 }
    // Cuando una entrada se registra bien, el parqueadero elegido ya no vale.
    LaunchedEffect(state.entryRegistrations) {
        if (state.entryRegistrations != handled) {
            handled = state.entryRegistrations
            spotChoice = AUTO_SPOT
            attempted = false
        }
    }
    // Para un carro, los libres que no son «para motos»; para una moto, también los de motos con cupo.
    val freeSpots = state.board?.spots.orEmpty().filter { !it.isOccupied && (vehicleType == "moto" || !it.forMotos) }
    val suggestedCode = freeSpots.firstOrNull { it.id == state.board?.suggestedSpotId }?.code
    // Si el parqueadero elegido se ocupó mientras tanto, se vuelve a la opción automática.
    LaunchedEffect(freeSpots) {
        if (spotChoice > 0 && freeSpots.none { it.id == spotChoice }) spotChoice = AUTO_SPOT
    }

    Column(
        modifier = modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        DomuxCard(Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Text("Registrar entrada de vehículo", style = MaterialTheme.typography.titleMedium)
                OutlinedTextField(
                    value = plate,
                    onValueChange = { plate = plateTyped(it) },
                    label = { Text("Placa *") },
                    supportingText = { Text("Ejemplo: ABC123. La app la busca sola al completarla.") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )

                when {
                    plate.length < VehiclesViewModel.PLATE_LENGTH -> Text(
                        "Escribe la placa completa (${VehiclesViewModel.PLATE_LENGTH} caracteres) para buscarla.",
                        style = MaterialTheme.typography.bodySmall
                    )

                    lookup == null -> Text("Buscando la placa...", style = MaterialTheme.typography.bodySmall)

                    lookup.kind == "residente" && lookup.vehicle != null -> ResidentPlatePanel(
                        vehicle = lookup.vehicle,
                        drivers = lookup.drivers.orEmpty(),
                        driverId = driverId,
                        onDriver = { driverId = it },
                        busy = state.busy,
                        onMovement = { type -> onMovement(lookup.vehicle, type, driverId.takeIf { it > 0 }) },
                        onMessage = onMessage
                    )

                    lookup.kind == "visitante_adentro" && lookup.entry != null -> {
                        DomuxStatusBadge("Adentro", DomuxBadgeTone.PROGRESS)
                        VehicleEntryDetails(lookup.entry, showSpot = true)
                        TextButton(onClick = { onExit(lookup.entry) }, enabled = !state.busy) {
                            Text("Registrar salida")
                        }
                    }

                    lookup.kind == "visitante_esperando" -> WaitingVisitorsPanel(
                        lookup = lookup,
                        spotCode = { id -> state.board?.spots.orEmpty().firstOrNull { it.id == id }?.code },
                        busy = state.busy,
                        onRegisterVehicle = onRegisterVehicle
                    )

                    else -> {
                        Text("Esta placa no está registrada. Registra a los visitantes:", style = MaterialTheme.typography.titleSmall)
                        lookup.known?.let { known ->
                            Text(
                                "Ya entró ${known.times} ${if (known.times == 1) "vez" else "veces"}" +
                                    (known.apartment?.let { " · visitó $it" } ?: ""),
                                style = MaterialTheme.typography.bodySmall
                            )
                        }
                        Text("Vehículo", style = MaterialTheme.typography.titleSmall)
                        Text("Tipo de vehículo", style = MaterialTheme.typography.labelLarge)
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            FilterChip(selected = vehicleType == "carro", onClick = { vehicleType = "carro" }, label = { Text("Carro") })
                            FilterChip(selected = vehicleType == "moto", onClick = { vehicleType = "moto" }, label = { Text("Moto") })
                        }
                        // Parqueadero: por defecto el primero libre; el guardia puede elegir otro o ninguno.
                        Text("Parqueadero", style = MaterialTheme.typography.labelLarge)
                        Row(
                            modifier = Modifier.horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            FilterChip(
                                selected = spotChoice == AUTO_SPOT,
                                onClick = { spotChoice = AUTO_SPOT },
                                label = { Text(if (suggestedCode != null) "Automático ($suggestedCode)" else "Automático") }
                            )
                            freeSpots.forEach { spot ->
                                FilterChip(
                                    selected = spotChoice == spot.id,
                                    onClick = { spotChoice = spot.id },
                                    label = {
                                        Text(
                                            if (spot.forMotos) "${spot.code} · motos ${spot.motosInside ?: 0}/${spot.motosCapacity ?: "?"}"
                                            else spot.code
                                        )
                                    }
                                )
                            }
                            FilterChip(
                                selected = spotChoice == NO_SPOT,
                                onClick = { spotChoice = NO_SPOT },
                                label = { Text("Sin parqueadero") }
                            )
                        }
                        if (freeSpots.isEmpty() && state.board != null) {
                            Text(
                                "No quedan parqueaderos libres: puedes registrarlos sin parqueadero.",
                                style = MaterialTheme.typography.bodySmall
                            )
                        }
                        Text("¿A qué apartamento van?", style = MaterialTheme.typography.titleSmall)
                        DomuxResidentSearchField(resident, { resident = it }, "Residente al que visitan *")
                        resident?.let { Text("Apartamento: ${it.apartment ?: "sin apartamento"}", style = MaterialTheme.typography.bodySmall) }

                        people.forEachIndexed { index, person ->
                            Text("Persona ${index + 1}", style = MaterialTheme.typography.titleSmall)
                            OutlinedTextField(
                                value = person.name,
                                onValueChange = { people[index] = person.copy(name = it) },
                                label = { Text("Nombre del visitante *") },
                                isError = attempted && person.name.isBlank(),
                                supportingText = {
                                    if (attempted && person.name.isBlank()) Text("El nombre es obligatorio")
                                },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth()
                            )
                            VisitorDocumentSection(
                                choice = person.documentChoice,
                                onChoice = { chosen ->
                                    // Sin documento no se guarda nada de la persona.
                                    people[index] = person.copy(
                                        documentChoice = chosen,
                                        document = if (chosen == DOCUMENT_GIVEN) person.document else ""
                                    )
                                },
                                document = person.document,
                                onDocument = { people[index] = person.copy(document = it) },
                                attempted = attempted
                            )
                            if (index > 0) {
                                TextButton(onClick = { people.removeAt(index) }) { Text("Quitar a esta persona") }
                            }
                        }
                        if (people.size < MAX_PEOPLE_PER_VEHICLE) {
                            TextButton(onClick = { people.add(PersonDraft()) }, modifier = Modifier.fillMaxWidth()) {
                                Text("+ Agregar otra persona")
                            }
                        }
                        Text(
                            "Todas las personas quedan con el mismo vehículo y el mismo parqueadero.",
                            style = MaterialTheme.typography.bodySmall,
                            color = DomuxColor.TextSoft
                        )
                        Button(
                            onClick = {
                                attempted = true
                                val target = resident
                                if (target == null) {
                                    onMessage("Selecciona el residente y el apartamento al que van.")
                                } else {
                                    val problem = when {
                                        people.any { it.name.isBlank() } -> "Escribe el nombre de cada persona."
                                        people.any { it.documentChoice.isEmpty() } -> DOCUMENT_MISSING_TEXT
                                        people.any { it.documentChoice == DOCUMENT_GIVEN && it.document.isBlank() } ->
                                            "Escribe el número del documento o marca «No quiso darlo»."
                                        else -> null
                                    }
                                    if (problem != null) {
                                        onMessage(problem)
                                    } else {
                                        onRegisterArrival(
                                            RegisterArrivalRequest(
                                                plate = plate,
                                                vehicleType = vehicleType,
                                                residentId = target.id,
                                                spotId = spotChoice.takeIf { it > 0 },
                                                withoutSpot = if (spotChoice == NO_SPOT) true else null,
                                                people = people.map { person ->
                                                    val given = person.documentChoice == DOCUMENT_GIVEN
                                                    ArrivalPerson(
                                                        visitorName = person.name.trim(),
                                                        visitorDocument = if (given) person.document.trim() else null,
                                                        documentRefused = person.documentChoice == DOCUMENT_REFUSED,
                                                        // Al dar el documento después del aviso, la persona acepta que se guarde.
                                                        mediaConsent = given
                                                    )
                                                }
                                            )
                                        ) {
                                            resident = null
                                            people.clear()
                                            people.add(PersonDraft())
                                            spotChoice = AUTO_SPOT
                                            attempted = false
                                        }
                                    }
                                }
                            },
                            enabled = !state.busy,
                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                        ) { Text("Registrar visitante") }
                    }
                }
            }
        }
    }
}

/** Placa de un residente: elegir quién conduce y marcar «Entró» o «Salió». */
@Composable
private fun ResidentPlatePanel(
    vehicle: ResidentVehicleItem,
    drivers: List<PlateDriver>,
    driverId: Int,
    onDriver: (Int) -> Unit,
    busy: Boolean,
    onMovement: (String) -> Unit,
    onMessage: (String) -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text("Vehículo de residente", style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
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
    Text("Apartamento: ${vehicle.apartment.orEmpty()}")
    Text("¿Quién lo conduce?", style = MaterialTheme.typography.labelLarge)
    if (drivers.isEmpty()) {
        Text(
            "Este apartamento no tiene residentes registrados con cuenta. Puedes marcar el movimiento sin conductor.",
            style = MaterialTheme.typography.bodySmall
        )
    } else {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            drivers.forEach { driver ->
                FilterChip(
                    selected = driverId == driver.id,
                    onClick = { onDriver(driver.id) },
                    label = { Text(driver.name) }
                )
            }
        }
    }
    val needsDriver = drivers.isNotEmpty() && driverId == 0
    val move = { type: String ->
        if (needsDriver) onMessage("Elige quién conduce el vehículo.") else onMovement(type)
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (vehicle.isInside) {
            Button(onClick = { move("salida") }, enabled = !busy) { Text("Salió") }
            TextButton(onClick = { move("entrada") }, enabled = !busy) { Text("Entró") }
        } else {
            Button(onClick = { move("entrada") }, enabled = !busy) { Text("Entró") }
            TextButton(onClick = { move("salida") }, enabled = !busy) { Text("Salió") }
        }
    }
    if (vehicle.lastMovementType != null) {
        Text(
            "Último movimiento: ${vehicle.lastMovementType} · ${vehicle.lastMovementAt.orEmpty()}",
            style = MaterialTheme.typography.bodySmall
        )
    }
}

/** Visitantes ya registrados con este vehículo: su autorización y, cuando haya una aprobada, la entrada del vehículo. */
@Composable
private fun WaitingVisitorsPanel(
    lookup: PlateLookup,
    spotCode: (Int) -> String?,
    busy: Boolean,
    onRegisterVehicle: (RegisterVehicleEntryRequest) -> Unit
) {
    val context = LocalContext.current
    val visitors = lookup.visitors.orEmpty()
    val approved = visitors.firstOrNull { it.approvalStatus == "aprobada" }
    Text("Visitantes registrados con este vehículo", style = MaterialTheme.typography.titleSmall)
    visitors.forEach { visitor -> WaitingVisitorRow(visitor) { phone -> dialPortal(context, phone) } }
    val first = visitors.firstOrNull()
    if (first != null) {
        val spotText = when {
            first.vehicleWithoutSpot -> "Sin parqueadero"
            first.vehicleSpotId != null -> "Parqueadero ${spotCode(first.vehicleSpotId) ?: "elegido"}"
            else -> "Parqueadero automático (el primero libre)"
        }
        Text(
            "${if (first.vehicleType == "moto") "Moto" else "Carro"} · $spotText",
            style = MaterialTheme.typography.bodyMedium
        )
    }
    if (approved != null && first != null) {
        Button(
            onClick = {
                onRegisterVehicle(
                    RegisterVehicleEntryRequest(
                        plate = lookup.plate,
                        visitId = approved.id,
                        spotId = first.vehicleSpotId,
                        withoutSpot = if (first.vehicleWithoutSpot) true else null,
                        vehicleType = first.vehicleType ?: "carro"
                    )
                )
            },
            enabled = !busy,
            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
        ) { Text("Registrar entrada del vehículo") }
        Text(
            "Cada persona registra su entrada desde la pestaña Visitas.",
            style = MaterialTheme.typography.bodySmall,
            color = DomuxColor.TextSoft
        )
    } else {
        Text(
            "Cuando el residente autorice a una de las personas, aquí podrás registrar la entrada del vehículo.",
            style = MaterialTheme.typography.bodySmall,
            color = DomuxColor.TextSoft
        )
    }
}

@Composable
private fun WaitingVisitorRow(visitor: WaitingVisitor, onCall: (String) -> Unit) {
    val pending = visitor.approvalStatus != "aprobada"
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(visitor.visitorName)
                Text(
                    "${visitor.residentName.orEmpty()} · ${visitor.apartment.orEmpty()}",
                    style = MaterialTheme.typography.bodySmall
                )
            }
            DomuxStatusBadge(
                if (pending) "Pendiente" else "Autorizada",
                if (pending) DomuxBadgeTone.PROGRESS else DomuxBadgeTone.SUCCESS
            )
        }
        val phone = visitor.residentPhone
        if (pending && !phone.isNullOrBlank()) {
            TextButton(onClick = { onCall(phone) }) { Text("Llamar al residente") }
        }
    }
}
