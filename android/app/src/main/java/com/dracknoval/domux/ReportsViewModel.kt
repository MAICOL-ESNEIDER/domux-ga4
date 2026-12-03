package com.dracknoval.domux

import androidx.lifecycle.viewModelScope
import com.dracknoval.domux.data.AdminSummaryCounts
import com.dracknoval.domux.data.ReportsOverview
import com.dracknoval.domux.data.RetrofitClient
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** Lo que la pantalla «Informes» necesita para dibujarse. */
data class ReportsUiState(
    // Los números de paquetes, visitas, vehículos y reservas (null mientras no llegan).
    val overview: ReportsOverview? = null,
    // Lo pendiente de hoy: viene del mismo resumen que usa el inicio de la administración.
    val counts: AdminSummaryCounts? = null,
    val loading: Boolean = false,
    val busy: Boolean = false,
    val message: String = "",
    val messageIsError: Boolean = false
)

/** Una fila de «Pendientes del día»: qué falta, cuánto y a qué pantalla lleva. */
data class PendingItem(val label: String, val count: Int, val detail: String?, val route: String)

/**
 * Arma la lista de «Pendientes del día» con los contadores del servidor. Solo trae lo que tiene algo
 * por atender: si no hay nada, la lista queda vacía y la pantalla dice que todo está al día.
 */
fun pendingOfTheDay(counts: AdminSummaryCounts?, orangeHours: Int, redHours: Int): List<PendingItem> {
    if (counts == null) return emptyList()
    val items = mutableListOf<PendingItem>()
    if (counts.pqrsOpen > 0) {
        val detail = when {
            counts.pqrsOverdue > 0 -> "${counts.pqrsOverdue} vencidas"
            counts.pqrsDueSoon > 0 -> "${counts.pqrsDueSoon} por vencer"
            else -> null
        }
        items += PendingItem("PQRS abiertas", counts.pqrsOpen, detail, "pqrs?filter=abierta")
    }
    if (counts.reservationsPending > 0) {
        items += PendingItem("Reservas por aprobar", counts.reservationsPending, "Esperan tu decisión", "reservations?filter=pendiente")
    }
    if (counts.visitsAwaitingAdmin > 0) {
        items += PendingItem("Visitas por autorizar", counts.visitsAwaitingAdmin, "Vienen a la administración o a la unidad", "registry?tab=visitas")
    }
    if (counts.packagesOver48 > 0) {
        val detail = if (counts.packagesOver72 > 0) "${counts.packagesOver72} con más de $redHours h" else null
        items += PendingItem("Paquetes con más de $orangeHours h sin reclamar", counts.packagesOver48, detail, "registry?tab=paquetes&filter=pendiente")
    }
    if (counts.visitorVehiclesOverdue > 0) {
        items += PendingItem("Vehículos de visitantes pasados de tiempo", counts.visitorVehiclesOverdue, "Pasaron el tiempo máximo", "vehicles")
    }
    return items
}

/** ViewModel de la pantalla «Informes» (solo lectura): no guarda nada, solo pide los números. */
class ReportsViewModel : DomuxViewModel() {
    private val api = RetrofitClient.api
    private val _state = MutableStateFlow(ReportsUiState())
    val state: StateFlow<ReportsUiState> = _state.asStateFlow()

    override fun postMessage(text: String, isError: Boolean) {
        _state.update { it.copy(message = text, messageIsError = isError) }
    }

    override fun setBusy(busy: Boolean) {
        _state.update { it.copy(busy = busy) }
    }

    fun dismissMessage() {
        _state.update { it.copy(message = "") }
    }

    init {
        refresh()
    }

    fun refresh() {
        viewModelScope.launch { load(quiet = false) }
    }

    /** Pone los números al día sin barra de carga ni avisos de error (actualización automática). */
    fun refreshQuietly() {
        viewModelScope.launch { load(quiet = true) }
    }

    private suspend fun load(quiet: Boolean) {
        if (!quiet) _state.update { it.copy(loading = true) }
        val overview = attempt("No se pudieron cargar los informes", onError = { if (!quiet) showError(it) }) {
            api.getReportsOverview(auth())
        }
        val summary = attempt("No se pudieron cargar los pendientes", onError = { if (!quiet) showError(it) }) {
            api.getAdminSummary(auth())
        }
        _state.update {
            it.copy(
                loading = false,
                overview = overview?.body() ?: it.overview,
                counts = summary?.body()?.counts ?: it.counts
            )
        }
    }
}
