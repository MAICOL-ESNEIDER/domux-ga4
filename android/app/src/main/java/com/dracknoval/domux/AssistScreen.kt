package com.dracknoval.domux

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavController
import com.dracknoval.domux.data.CreateVisitQrPassRequest
import com.dracknoval.domux.data.QrVisitor
import com.dracknoval.domux.data.ResidentSummary

/**
 * «Ayudar a un residente»: la administración busca al residente y, con un toque, le reserva una zona,
 * le crea una PQRS o le crea un QR de visitas. Lo hecho queda como «Atención asistida»: se anota que lo
 * hizo la administración y el residente recibe un aviso en la app. El motivo de la ayuda no se guarda.
 */
@Composable
fun AssistScreen(navController: NavController, viewModel: AssistViewModel = viewModel()) {
    val state by viewModel.state.collectAsState()
    var resident by remember { mutableStateOf<ResidentSummary?>(null) }
    var qrOpen by rememberSaveable { mutableStateOf(false) }

    DomuxScreenScaffold(title = "Ayudar a un residente", navController = navController) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(horizontal = 16.dp, vertical = 10.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            if (state.message.isNotBlank()) {
                DomuxMessageBanner(state.message, state.messageIsError) { viewModel.dismissMessage() }
            }
            DomuxCard(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        "Úsalo cuando un residente no puede hacerlo solo: llegó a la administración o llamó por teléfono.",
                        style = MaterialTheme.typography.bodyMedium
                    )
                    Text(
                        "Lo que hagas queda anotado como atención asistida, hecha por la administración, y el residente " +
                            "recibe un aviso en la app. No se guarda el motivo.",
                        style = MaterialTheme.typography.bodySmall
                    )
                    DomuxResidentSearchField(
                        selectedResident = resident,
                        onSelectResident = {
                            resident = it
                            qrOpen = false
                        },
                        label = "Busca al residente *"
                    )
                }
            }

            val selected = resident
            if (selected != null) {
                DomuxCard(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            DomuxStatusBadge("Atención asistida", DomuxBadgeTone.PROGRESS)
                        }
                        Text(
                            "Ayudar a ${selected.name}" + (selected.apartment?.let { " · $it" } ?: ""),
                            style = MaterialTheme.typography.titleMedium
                        )
                        Button(
                            onClick = { navController.navigate("reservations?residentId=${selected.id}") },
                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                        ) { Text("Reservar una zona") }
                        Button(
                            onClick = { navController.navigate("pqrs?residentId=${selected.id}") },
                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                        ) { Text("Crear una PQRS") }
                        OutlinedButton(
                            onClick = { qrOpen = !qrOpen },
                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                        ) { Text(if (qrOpen) "Cerrar el QR de visitas" else "Crear un QR de visitas") }
                    }
                }
                if (qrOpen) {
                    AssistQrForm(
                        resident = selected,
                        busy = state.busy,
                        onMessage = { viewModel.showNotice(it) },
                        onCreate = { request, onSuccess -> viewModel.createQrFor(selected.name, request, onSuccess) },
                        onDone = { qrOpen = false }
                    )
                }
            }
        }
    }
}

/**
 * El formulario del QR de visitas a nombre del residente: fechas y hasta [QR_MAX_PEOPLE] personas con
 * nombre, apellido y documento. El servidor revisa lo mismo que cuando lo crea el residente.
 */
@Composable
private fun AssistQrForm(
    resident: ResidentSummary,
    busy: Boolean,
    onMessage: (String) -> Unit,
    onCreate: (CreateVisitQrPassRequest, onSuccess: () -> Unit) -> Unit,
    onDone: () -> Unit
) {
    var label by rememberSaveable { mutableStateOf("") }
    var startDate by rememberSaveable { mutableStateOf(colombiaToday()) }
    var endDate by rememberSaveable { mutableStateOf(colombiaToday()) }
    val people = remember { mutableStateListOf(QrVisitorRow()) }
    var attempted by rememberSaveable { mutableStateOf(false) }

    DomuxCard(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("QR de visitas para ${resident.name}", style = MaterialTheme.typography.titleMedium)
            Text("Hasta $QR_MAX_PEOPLE personas por QR. La portería verifica el nombre y el documento de cada una.")
            OutlinedTextField(
                value = label,
                onValueChange = { label = it.take(60) },
                label = { Text("Nombre del QR (opcional)") },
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
            Button(
                onClick = {
                    attempted = true
                    val problem = people.firstNotNullOfOrNull { qrNameProblem(it.name) ?: qrDocumentProblem(it.document) }
                    if (problem != null) {
                        onMessage("Revisa los datos de las personas: $problem")
                    } else {
                        val request = CreateVisitQrPassRequest(
                            label = label.trim().ifEmpty { null },
                            validFrom = startDate,
                            validUntil = endDate,
                            maxPeople = people.size,
                            visitors = people.map { QrVisitor(it.name.trim(), cleanDocument(it.document)) },
                            residentId = resident.id
                        )
                        onCreate(request) {
                            label = ""
                            people.clear()
                            people.add(QrVisitorRow())
                            attempted = false
                            onDone()
                        }
                    }
                },
                enabled = !busy,
                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
            ) { Text("Crear el QR a nombre de ${resident.name}") }
        }
    }
}
