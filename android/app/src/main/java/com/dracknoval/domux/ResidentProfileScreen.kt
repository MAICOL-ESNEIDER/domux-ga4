package com.dracknoval.domux

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavController
import com.dracknoval.domux.data.ResidentialUnitData
import com.dracknoval.domux.data.UserData
import com.dracknoval.domux.data.fullName
import com.dracknoval.domux.data.healthSummary
import com.dracknoval.domux.ui.theme.DomuxColor

/**
 * «Mi perfil» del residente (HU-019). La pantalla solo dibuja: los datos y el guardado están en
 * [ResidentProfileViewModel].
 */
@Composable
fun ResidentProfileScreen(navController: NavController, viewModel: ResidentProfileViewModel = viewModel()) {
    val state by viewModel.state.collectAsState()

    DomuxScreenScaffold(title = "Mi perfil", navController = navController, showQuickActions = false) { padding ->
        Column(Modifier.fillMaxSize().padding(padding)) {
            // El aviso queda fijo arriba: se ve aunque la persona esté abajo, en el botón de guardar.
            DomuxMessageBanner(
                state.message, state.messageIsError,
                Modifier.padding(start = 20.dp, end = 20.dp, top = 12.dp)
            ) { viewModel.dismissMessage() }
            ProfileContent(state, viewModel, navController, Modifier.weight(1f))
        }
    }
}

@Composable
private fun ProfileContent(
    state: ResidentProfileUiState,
    viewModel: ResidentProfileViewModel,
    navController: NavController,
    modifier: Modifier = Modifier
) {
    Column(
        modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        if (state.loading) CircularProgressIndicator()
        state.user?.let { profile ->
            ProfileSummary(profile)
            Text("Datos que puedes actualizar", style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(
                state.email, viewModel::onEmail,
                label = { Text("Correo") }, singleLine = true, modifier = Modifier.fillMaxWidth()
            )
            DomuxPhoneField(state.phone, viewModel::onPhone, error = state.phoneError)
            if (viewModel.contactChanged(state)) {
                OutlinedTextField(
                    state.currentPassword, viewModel::onCurrentPassword,
                    label = { Text("Tu contraseña actual *") },
                    supportingText = { Text("Se pide para cambiar el correo o el teléfono.") },
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
            if (profile.contactPendingVerification) {
                DomuxStatusBadge("Contacto pendiente de verificar por la administración", DomuxBadgeTone.PROGRESS)
            }
            Button(
                onClick = { viewModel.save() },
                enabled = !state.busy,
                modifier = Modifier.fillMaxWidth()
            ) { Text(if (state.busy) "Guardando..." else "Guardar cambios") }
            Text(
                "Para cambiar apartamento, tipo de residente, parentesco, documento, mascotas o vehículos, " +
                    "solicítalo a administración mediante una PQRS o en la oficina.",
                style = MaterialTheme.typography.bodyMedium
            )
            TextButton(onClick = { navController.navigate("pqrs") }) {
                Text("Crear PQRS para solicitar un cambio")
            }
        }
        state.unit?.let { HouseholdSummary(it) }
        Spacer(Modifier.height(6.dp))
    }
}

@Composable
private fun ProfileSummary(profile: UserData) {
    DomuxCard(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(profile.fullName ?: profile.name, style = MaterialTheme.typography.titleMedium)
            Text("Documento: ${profile.documentId.orEmpty()}")
            Text("Apartamento: ${profile.apartment ?: "Sin asignar"}")
            Text("Tipo de residente: ${profile.occupancyType ?: "—"}")
            Text("Rol: ${roleLabel(profile.role)}")
        }
    }
}

/**
 * Lo que la unidad tiene registrado del hogar, solo para leer (Mi perfil y la ficha del residente).
 * Va en pestañas (Resumen, Integrantes, Mascotas y Vehículos) para que no sea una lista larga.
 */
@Composable
internal fun HouseholdSummary(unit: ResidentialUnitData) {
    var tab by rememberSaveable { mutableStateOf(0) }
    val tabs = listOf(
        "Resumen",
        "Integrantes (${unit.members.size})",
        "Mascotas (${unit.pets.size})",
        "Vehículos (${unit.vehicles.size})"
    )
    Text("Información del hogar", style = MaterialTheme.typography.titleLarge, modifier = Modifier.semantics { heading() })
    DomuxSectionTabs(tabs, tab) { tab = it }
    when (tab) {
        0 -> DomuxCard(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                unit.residents.forEach { resident ->
                    Text("${resident.name} · ${resident.occupancyType ?: "residente"}", style = MaterialTheme.typography.titleSmall)
                }
                Text("Parqueadero: ${unit.parkingIdentifier ?: "No registrado"}")
                Text("Cuarto útil: ${unit.storageIdentifier ?: "No registrado"}")
                Text("Seguro de mascotas: ${if (unit.petInsurance) unit.petInsurer ?: "Sí" else "No"}")
            }
        }
        1 -> {
            if (unit.members.isEmpty()) Text("No hay integrantes registrados.", color = DomuxColor.TextMuted)
            unit.members.forEach { member ->
                DomuxCard(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text(member.fullName, style = MaterialTheme.typography.titleSmall)
                        Text("Parentesco: ${member.otherRelationship ?: relationshipLabel(member.relationship)}")
                        Text("Fecha de nacimiento: ${member.birthDate}")
                    }
                }
            }
        }
        2 -> {
            if (unit.pets.isEmpty()) Text("No hay mascotas registradas.", color = DomuxColor.TextMuted)
            unit.pets.forEach { pet ->
                DomuxCard(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text(pet.name, style = MaterialTheme.typography.titleSmall)
                        Text("${pet.species} · ${pet.breed} · ${pet.ageYears} años")
                        Text(pet.healthSummary, style = MaterialTheme.typography.bodySmall, color = DomuxColor.TextMuted)
                    }
                }
            }
        }
        else -> {
            if (unit.vehicles.isEmpty()) Text("No hay vehículos registrados.", color = DomuxColor.TextMuted)
            unit.vehicles.forEach { vehicle ->
                DomuxCard(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text("${vehicle.type} ${vehicle.plate}", style = MaterialTheme.typography.titleSmall)
                        Text("${vehicle.makeModel} · ${vehicle.year}")
                    }
                }
            }
        }
    }
}
