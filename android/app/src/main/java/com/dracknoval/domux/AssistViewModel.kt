package com.dracknoval.domux

import androidx.lifecycle.viewModelScope
import com.dracknoval.domux.data.CreateVisitQrPassRequest
import com.dracknoval.domux.data.RetrofitClient
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** Lo que la pantalla «Ayudar a un residente» necesita para dibujarse. */
data class AssistUiState(
    val busy: Boolean = false,
    val message: String = "",
    val messageIsError: Boolean = false,
    // Sube cada vez que se crea un QR; el formulario lo mira para limpiarse.
    val qrCreated: Int = 0
)

/**
 * ViewModel de «Ayudar a un residente»: la administración hace algo a nombre de un residente que no
 * pudo hacerlo solo. La reserva y la PQRS se crean en sus pantallas de siempre (ya aceptan «a nombre
 * de»); aquí solo se crea el QR de visitas. En los tres casos el servidor anota que lo hizo la
 * administración y le avisa al residente. El motivo de la ayuda no se guarda.
 */
class AssistViewModel : DomuxViewModel() {
    private val api = RetrofitClient.api
    private val _state = MutableStateFlow(AssistUiState())
    val state: StateFlow<AssistUiState> = _state.asStateFlow()

    override fun postMessage(text: String, isError: Boolean) {
        _state.update { it.copy(message = text, messageIsError = isError) }
    }

    override fun setBusy(busy: Boolean) {
        _state.update { it.copy(busy = busy) }
    }

    fun dismissMessage() {
        _state.update { it.copy(message = "") }
    }

    /** Crea el QR de visitas a nombre del residente [residentName]; [request] ya trae su `residentId`. */
    fun createQrFor(residentName: String, request: CreateVisitQrPassRequest, onSuccess: () -> Unit) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo crear el QR") { api.createVisitQrPass(auth(), request) }
            } ?: return@launch
            showSuccess("Listo: creaste un QR de visitas a nombre de $residentName. Se le avisó en la app.")
            _state.update { it.copy(qrCreated = it.qrCreated + 1) }
            onSuccess()
        }
    }
}
