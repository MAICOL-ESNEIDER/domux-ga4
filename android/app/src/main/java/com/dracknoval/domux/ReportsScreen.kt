package com.dracknoval.domux

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavController
import com.dracknoval.domux.data.ReportsOverview

/**
 * «Informes» de la administración: arriba, lo pendiente del día (cada fila lleva a su lista) y abajo
 * los números de paquetes, visitas, vehículos y reservas. Solo se consulta: aquí no se cambia nada.
 */
@Composable
fun ReportsScreen(navController: NavController, viewModel: ReportsViewModel = viewModel()) {
    val state by viewModel.state.collectAsState()
    OnScreenRefresh { viewModel.refresh() }
    OnScreenAutoRefresh { viewModel.refreshQuietly() }
    val overview = state.overview ?: ReportsOverview()
    val pending = pendingOfTheDay(state.counts, overview.packages.orangeHours, overview.packages.redHours)

    DomuxScreenScaffold(title = "Informes", navController = navController) { padding ->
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
            if (state.loading) LinearProgressIndicator(Modifier.fillMaxWidth())

            ReportTitle("Pendientes del día")
            DomuxCard(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    when {
                        state.counts == null && state.loading -> Text("Cargando lo pendiente...")
                        state.counts == null -> Text("No pudimos cargar lo pendiente. Toca el ícono de recargar.")
                        pending.isEmpty() -> Text("Todo está al día: no hay nada pendiente.")
                        else -> pending.forEach { item ->
                            PendingRow(item) { navController.openMainDestination(item.route) }
                        }
                    }
                }
            }

            ReportTitle("Paquetes")
            ReportCard(
                "Esperando en portería" to overview.packages.waiting,
                "Entregados" to overview.packages.delivered,
                "Con más de ${overview.packages.orangeHours} h sin reclamar" to overview.packages.overOrange,
                "Con más de ${overview.packages.redHours} h sin reclamar" to overview.packages.overRed,
                "Total" to overview.packages.total
            )

            ReportTitle("Visitas")
            ReportCard(
                "Adentro ahora" to overview.visits.inside,
                "Entraron hoy" to overview.visits.enteredToday,
                "Esperan respuesta" to overview.visits.pendingApproval,
                "Por autorizar la administración" to overview.visits.awaitingAdmin,
                "Total" to overview.visits.total
            )

            ReportTitle("Vehículos")
            ReportCard(
                "De visitantes adentro" to overview.vehicles.visitorsInside,
                "De visitantes pasados de tiempo" to overview.vehicles.visitorsOverdue,
                "De residentes adentro" to overview.vehicles.residentsInside,
                "De residentes registrados" to overview.vehicles.residentsTotal
            )

            ReportTitle("Reservas")
            ReportCard(
                "Por aprobar" to overview.reservations.toApprove,
                "Hoy" to overview.reservations.today,
                "Aprobadas que vienen" to overview.reservations.upcomingApproved,
                "Total" to overview.reservations.total
            )
        }
    }
}

@Composable
private fun ReportTitle(text: String) {
    Text(
        text,
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.SemiBold,
        modifier = Modifier.semantics { heading() }
    )
}

/** Una fila de «Pendientes del día»; se toca para abrir la lista de eso. */
@Composable
private fun PendingRow(item: PendingItem, onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .clickable(role = Role.Button, onClickLabel = "Ver ${item.label}", onClick = onClick),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(item.count.toString(), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Column(Modifier.weight(1f)) {
            Text(item.label, style = MaterialTheme.typography.titleSmall)
            item.detail?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
        }
    }
}

/** Una tarjeta con una línea por número: el nombre a la izquierda y la cantidad a la derecha. */
@Composable
private fun ReportCard(vararg lines: Pair<String, Int>) {
    DomuxCard(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            lines.forEach { (label, value) ->
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(label, modifier = Modifier.weight(1f))
                    Text(value.toString(), fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}
