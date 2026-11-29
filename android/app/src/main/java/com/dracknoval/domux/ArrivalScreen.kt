package com.dracknoval.domux

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.navigation.NavController

/** Una opción de «¿Qué llegó?»: lo que el guardia toca y la pantalla de registro que abre. */
private class ArrivalOption(val icon: Int, val title: String, val detail: String, val route: String)

private val arrivalOptions = listOf(
    ArrivalOption(R.drawable.ic_person, "Visita", "Una persona que viene a ver a un residente", "registry?tab=registrar-visita&type=visitante"),
    ArrivalOption(R.drawable.ic_check_circle, "Domicilio", "Un pedido o un domiciliario", "registry?tab=registrar-visita&type=domiciliario"),
    ArrivalOption(R.drawable.ic_building, "Contratista o técnico", "Alguien que viene a hacer un trabajo", "registry?tab=registrar-visita&type=contratista"),
    ArrivalOption(R.drawable.ic_package, "Paquete", "Una caja o un sobre para un residente", "registry?tab=registrar-paquete")
)

/**
 * «¿Qué llegó?»: el primer paso para registrar a quien llega a la portería. El guardia elige con un
 * botón grande qué llegó; el siguiente paso (buscar al residente y confirmar) es el formulario de
 * registro, que ya abre con el tipo elegido. Así se registra en 3 toques: «Llegó alguien», el tipo y
 * «Registrar».
 */
@Composable
fun ArrivalScreen(navController: NavController) {
    DomuxScreenScaffold(title = "Llegó alguien", navController = navController, showQuickActions = false) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                "¿Qué llegó?",
                style = MaterialTheme.typography.titleLarge,
                modifier = Modifier.semantics { heading() }
            )
            Text(
                "Elige una opción. En el siguiente paso buscas al residente y confirmas.",
                style = MaterialTheme.typography.bodyMedium
            )
            arrivalOptions.forEach { option ->
                // Botones grandes (más de 56 dp) para poder tocarlos de pie y con prisa.
                Button(
                    onClick = { navController.navigate(option.route) },
                    modifier = Modifier.fillMaxWidth().heightIn(min = 72.dp)
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                        Icon(painterResource(option.icon), contentDescription = null, modifier = Modifier.size(28.dp))
                        Column(Modifier.weight(1f)) {
                            Text(option.title, style = MaterialTheme.typography.titleMedium)
                            Text(option.detail, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
            Spacer(Modifier.size(4.dp))
            OutlinedButton(
                onClick = { navController.navigate("registry?tab=escanear") },
                modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp)
            ) { Text("Escanear un código (QR de visita o código de entrega)") }
        }
    }
}
