package com.dracknoval.domux

import androidx.lifecycle.viewModelScope
import com.dracknoval.domux.data.CreateVisitQrPassRequest
import com.dracknoval.domux.data.ExpectedVisitRequest
import com.dracknoval.domux.data.RegisterVehicleEntryRequest
import com.dracknoval.domux.data.QrArchiveRequest
import com.dracknoval.domux.data.QrLabelRequest
import com.dracknoval.domux.data.QrReactivateRequest
import com.dracknoval.domux.data.QrVisitorEntryRequest
import com.dracknoval.domux.data.QrVisitorExitRequest
import com.dracknoval.domux.data.RegisterVisitRequest
import com.dracknoval.domux.data.RetrofitClient
import com.dracknoval.domux.data.Session
import com.dracknoval.domux.data.Visit
import com.dracknoval.domux.data.VisitDecisionRequest
import com.dracknoval.domux.data.VisitEntryRequest
import com.dracknoval.domux.data.VisitExitRequest
import com.dracknoval.domux.data.VisitQrInspectionResponse
import com.dracknoval.domux.data.VisitQrPass
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** Todo lo que las pantallas de visitas y de códigos QR necesitan para dibujarse. */
data class VisitsUiState(
    val visits: List<Visit> = emptyList(),
    val page: PageInfo = PageInfo(),
    // null = todas; «pendiente», «aprobada» o «rechazada».
    val statusFilter: String? = null,
    // Solo las que entraron y todavía no registran salida (HU-032).
    val insideOnly: Boolean = false,
    val search: String = "",
    // Fechas del historial en formato AAAA-MM-DD; vacías = sin límite (HU-030).
    val dateFrom: String = "",
    val dateTo: String = "",
    val loading: Boolean = false,
    val loadingMore: Boolean = false,
    val busy: Boolean = false,
    val message: String = "",
    val messageIsError: Boolean = false,
    // Las visitas que siguen adentro; el guardia que entra al turno las ve al cambiar de guardia (HU-032).
    val insideAlert: List<Visit>? = null,
    // Códigos QR del residente (HU-027 y HU-033).
    val qrPasses: List<VisitQrPass> = emptyList(),
    // Los QR que el residente guardó aparte (solo se piden cuando abre «Archivados»).
    val qrArchived: List<VisitQrPass> = emptyList(),
    val showQrArchived: Boolean = false,
    val activeQrPass: VisitQrPass? = null,
    // El QR que el guardia escaneó y lo que el servidor dijo de él.
    val scannedToken: String? = null,
    val qrInspection: VisitQrInspectionResponse? = null,
    // Técnicos y contratistas que la administración espera para las zonas comunes.
    val expected: List<Visit> = emptyList(),
    // La visita que acaba de entrar por un QR que trae vehículo: falta registrar la entrada del vehículo.
    val qrVehicleVisitId: Int? = null
)

/**
 * ViewModel de las visitas (HU-027 y HU-030 a HU-033): historial con filtros y páginas,
 * entrada y salida con estadía prevista, alerta de visitas sin salida, y los códigos QR
 * (el residente los crea y comparte; el guardia los escanea).
 */
class VisitsViewModel : DomuxViewModel() {
    private val api = RetrofitClient.api
    private val _state = MutableStateFlow(VisitsUiState())
    val state: StateFlow<VisitsUiState> = _state.asStateFlow()

    // Cada carga lleva un número: una respuesta vieja que llega tarde se descarta.
    private var loadTicket = 0

    init {
        refresh()
        if (Session.isResident) {
            viewModelScope.launch { loadQrPasses() }
        }
    }

    override fun postMessage(text: String, isError: Boolean) {
        _state.update { it.copy(message = text, messageIsError = isError) }
    }

    override fun setBusy(busy: Boolean) {
        _state.update { it.copy(busy = busy) }
    }

    fun dismissMessage() {
        _state.update { it.copy(message = "") }
    }

    // --- Historial con filtros (HU-030 y HU-032) ---------------------------------

    fun refresh() {
        viewModelScope.launch {
            loadVisits(1)
            if (Session.isAdmin || Session.isGuard) loadExpected()
        }
    }

    /**
     * Pone las visitas al día sin barra de carga ni avisos de error (la usa la actualización automática).
     * Si la persona ya bajó a otras páginas con «Ver más», no se toca la lista para no hacerle perder el sitio.
     */
    fun refreshQuietly() {
        viewModelScope.launch {
            if (_state.value.page.page <= 1) loadVisits(1, quiet = true)
            if (Session.isAdmin || Session.isGuard) loadExpected(quiet = true)
            if (Session.isResident) loadQrPasses(quiet = true)
        }
    }

    private suspend fun loadVisits(page: Int, append: Boolean = false, quiet: Boolean = false) {
        val ticket = ++loadTicket
        if (!quiet) _state.update { it.copy(loading = !append, loadingMore = append) }
        val current = _state.value
        val response = attempt("No se pudieron cargar las visitas", onError = { if (!quiet) showError(it) }) {
            api.getVisits(
                auth(),
                search = current.search.trim().ifEmpty { null },
                status = current.statusFilter,
                dateFrom = current.dateFrom.ifBlank { null },
                dateTo = current.dateTo.ifBlank { null },
                inside = if (current.insideOnly) "true" else null,
                page = page
            )
        }
        if (ticket != loadTicket) return
        val body = response?.body()
        _state.update { old ->
            if (body == null) {
                old.copy(loading = false, loadingMore = false)
            } else {
                val received = body.visits.orEmpty()
                old.copy(
                    loading = false,
                    loadingMore = false,
                    // Si entró una visita nueva mientras se pasaba de página, no se repite ninguna.
                    visits = if (append) (old.visits + received).distinctBy { it.id } else received,
                    page = PageInfo(body.page, body.totalPages.coerceAtLeast(1), body.total)
                )
            }
        }
    }

    fun loadMore() {
        val current = _state.value
        if (current.loading || current.loadingMore || current.page.page >= current.page.totalPages) return
        viewModelScope.launch { loadVisits(current.page.page + 1, append = true) }
    }

    fun setStatusFilter(status: String?) {
        if (_state.value.statusFilter == status) return
        _state.update { it.copy(statusFilter = status) }
        refresh()
    }

    fun setInsideOnly(value: Boolean) {
        if (_state.value.insideOnly == value) return
        _state.update { it.copy(insideOnly = value) }
        refresh()
    }

    fun setSearch(text: String) {
        if (_state.value.search == text) return
        _state.update { it.copy(search = text) }
        refresh()
    }

    fun setDates(from: String, to: String) {
        if (_state.value.dateFrom == from && _state.value.dateTo == to) return
        _state.update { it.copy(dateFrom = from, dateTo = to) }
        refresh()
    }

    fun clearFilters() {
        _state.update {
            it.copy(statusFilter = null, insideOnly = false, search = "", dateFrom = "", dateTo = "")
        }
        refresh()
    }

    /** Después de cambiar de guardia: avisa de las visitas que entraron y siguen adentro (HU-032). */
    fun checkVisitsInside() {
        viewModelScope.launch {
            val response = attempt("No se pudieron consultar las visitas que siguen adentro") {
                api.getVisits(auth(), inside = "true", pageSize = 200)
            } ?: return@launch
            val inside = response.body()?.visits.orEmpty()
            _state.update { it.copy(insideAlert = inside.takeIf { list -> list.isNotEmpty() }) }
        }
    }

    fun dismissInsideAlert() {
        _state.update { it.copy(insideAlert = null) }
    }

    // --- Registro, autorización, entrada y salida --------------------------------

    fun registerVisit(request: RegisterVisitRequest, onSuccess: () -> Unit) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo registrar la visita") { api.registerVisit(auth(), request) }
            } ?: return@launch
            showSuccess("Registro enviado. El residente recibirá una solicitud para autorizar el ingreso.")
            onSuccess()
            loadVisits(1)
        }
    }

    fun decide(visit: Visit, decision: String) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo responder la solicitud") {
                    api.decideVisit(auth(), visit.id, VisitDecisionRequest(decision))
                }
            } ?: return@launch
            showSuccess(if (decision == "aprobada") "Acceso autorizado." else "Acceso rechazado.")
            loadVisits(1)
        }
    }

    private suspend fun loadExpected(quiet: Boolean = false) {
        val response = attempt(
            "No se pudieron cargar los técnicos esperados",
            onError = { if (!quiet) showError(it) }
        ) { api.getExpectedUnitVisits(auth()) } ?: return
        _state.update { it.copy(expected = response.body()?.visits.orEmpty()) }
    }

    /** La administración anuncia un técnico o contratista para las zonas comunes. */
    fun registerExpected(request: ExpectedVisitRequest, onSuccess: () -> Unit) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo anunciar la visita") { api.registerExpectedUnitVisit(auth(), request) }
            } ?: return@launch
            showSuccess("Listo: la portería ya sabe que llega ${request.visitorName}.")
            onSuccess()
            loadExpected()
        }
    }

    fun cancelExpected(visit: Visit) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo cancelar") { api.cancelExpectedUnitVisit(auth(), visit.id) }
            } ?: return@launch
            showSuccess("Visita esperada cancelada.")
            loadExpected()
        }
    }

    /** El residente dijo por teléfono que no deja entrar a la visita. */
    fun rejectByCall(visit: Visit) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo registrar la respuesta") { api.rejectVisitByCall(auth(), visit.id) }
            } ?: return@launch
            showSuccess("Quedó registrado que el residente no autorizó la entrada de ${visit.visitorName}.")
            loadVisits(1)
        }
    }

    fun authorizeByCall(visit: Visit) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo registrar la autorización") { api.authorizeVisitByCall(auth(), visit.id) }
            } ?: return@launch
            showSuccess("Autorización por llamada registrada.")
            loadVisits(1)
        }
    }

    /** Registra la entrada; stayMinutes es la estadía prevista que el guardia anotó (HU-031), o null. */
    fun registerEntry(visit: Visit, stayMinutes: Int?, onSuccess: () -> Unit) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo registrar la entrada") {
                    api.registerVisitEntry(auth(), visit.id, VisitEntryRequest(stayMinutes))
                }
            } ?: return@launch
            showSuccess("Entrada registrada.")
            onSuccess()
            loadVisits(1)
            if (visit.forUnit) loadExpected()
        }
    }

    fun registerExit(visit: Visit, returningToday: Boolean, onSuccess: () -> Unit) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo registrar la salida") {
                    api.registerVisitExit(auth(), visit.id, VisitExitRequest(returningToday))
                }
            } ?: return@launch
            showSuccess(
                if (returningToday) "Salida registrada; puede regresar hoy." else "Salida definitiva registrada."
            )
            onSuccess()
            loadVisits(1)
        }
    }

    // --- Códigos QR del residente (HU-027 y HU-033) ------------------------------

    private suspend fun loadQrPasses(quiet: Boolean = false) {
        val response = attempt(
            "No se pudieron cargar los códigos QR",
            onError = { if (!quiet) showError(it) }
        ) { api.getVisitQrPasses(auth()) } ?: return
        val passes = response.body()?.qrPasses.orEmpty()
        val archived = if (_state.value.showQrArchived) {
            attempt("No se pudieron cargar los QR archivados") { api.getVisitQrPasses(auth(), archived = true) }
                ?.body()?.qrPasses.orEmpty()
        } else {
            _state.value.qrArchived
        }
        _state.update { old ->
            // Si el QR que se está mostrando sigue en la lista, se muestra su versión nueva.
            old.copy(
                qrPasses = passes,
                qrArchived = archived,
                activeQrPass = (passes + archived).firstOrNull { it.id == old.activeQrPass?.id }
            )
        }
    }

    /** Abre o cierra la lista de QR archivados. */
    fun showArchivedQr(show: Boolean) {
        _state.update { it.copy(showQrArchived = show) }
        viewModelScope.launch { loadQrPasses() }
    }

    /** Le pone (o quita, con texto vacío) el nombre a un QR. */
    fun renameQrPass(pass: VisitQrPass, label: String) {
        viewModelScope.launch {
            val response = withBusy {
                attempt("No se pudo guardar el nombre") {
                    api.renameVisitQrPass(auth(), pass.id, QrLabelRequest(label.trim().ifEmpty { null }))
                }
            } ?: return@launch
            response.body()?.qrPass?.let { renamed -> _state.update { it.copy(activeQrPass = renamed) } }
            showSuccess("Nombre guardado.")
            loadQrPasses()
        }
    }

    /** Guarda aparte un QR que ya no sirve, o lo saca del archivo. */
    fun archiveQrPass(pass: VisitQrPass, archived: Boolean) {
        viewModelScope.launch {
            withBusy {
                attempt(if (archived) "No se pudo archivar el QR" else "No se pudo sacar el QR del archivo") {
                    api.archiveVisitQrPass(auth(), pass.id, QrArchiveRequest(archived))
                }
            } ?: return@launch
            _state.update { if (it.activeQrPass?.id == pass.id) it.copy(activeQrPass = null) else it }
            showSuccess(if (archived) "QR archivado." else "QR fuera del archivo.")
            loadQrPasses()
        }
    }

    /** Vuelve a dejar vigente un QR revocado o vencido (el vencido empieza hoy con la misma duración). */
    fun reactivateQrPass(pass: VisitQrPass) {
        viewModelScope.launch {
            val response = withBusy {
                attempt("No se pudo reactivar el QR") { api.reactivateVisitQrPass(auth(), pass.id, QrReactivateRequest()) }
            } ?: return@launch
            response.body()?.qrPass?.let { reactivated -> _state.update { it.copy(activeQrPass = reactivated) } }
            showSuccess("QR reactivado.")
            loadQrPasses()
        }
    }

    fun createQrPass(request: CreateVisitQrPassRequest, onSuccess: () -> Unit) {
        viewModelScope.launch {
            val response = withBusy {
                attempt("No se pudo crear el QR") { api.createVisitQrPass(auth(), request) }
            } ?: return@launch
            val created = response.body()?.qrPass
            _state.update { it.copy(activeQrPass = created) }
            showSuccess("Código QR creado.")
            onSuccess()
            loadQrPasses()
            // La lista no trae siempre el mismo objeto; el recién creado sigue siendo el que se muestra.
            if (created != null) _state.update { it.copy(activeQrPass = created) }
        }
    }

    fun selectQrPass(pass: VisitQrPass?) {
        _state.update { it.copy(activeQrPass = pass) }
    }

    fun revokeQrPass(pass: VisitQrPass) {
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo revocar el QR") { api.revokeVisitQrPass(auth(), pass.id) }
            } ?: return@launch
            showSuccess("QR revocado.")
            loadQrPasses()
        }
    }

    // --- Ingreso y salida por QR en la portería ----------------------------------

    /** El guardia escaneó un QR de visitas; el texto empieza por «DOMUX:» y sigue el código. */
    fun onQrScanned(raw: String) {
        val token = raw.removePrefix(QR_PREFIX).takeIf { raw.startsWith(QR_PREFIX) && it.isNotBlank() }
        if (token == null) {
            showError("El código leído no es un QR válido de DOMUX.")
            return
        }
        viewModelScope.launch { inspectQr(token) }
    }

    private suspend fun inspectQr(token: String) {
        val response = attempt("No se pudo consultar el QR") { api.inspectVisitQr(auth(), token) } ?: return
        _state.update {
            it.copy(
                scannedToken = token,
                qrInspection = response.body(),
                // El vehículo pendiente es de un solo QR: al escanear otro no se arrastra (se enviaría la placa del
                // segundo con la visita del primero). Al volver a consultar el mismo QR sí se conserva.
                qrVehicleVisitId = if (it.scannedToken == token) it.qrVehicleVisitId else null
            )
        }
    }

    /** Entrada de una persona nueva por el QR escaneado (HU-033: el nombre puede venir de la lista del QR). */
    fun enterQrVisitor(name: String, stayMinutes: Int?, onSuccess: () -> Unit) {
        val token = _state.value.scannedToken ?: return
        viewModelScope.launch {
            val response = withBusy {
                attempt("No se pudo registrar el ingreso QR") {
                    api.enterVisitQr(
                        auth(), token, QrVisitorEntryRequest(visitorName = name.trim(), expectedStayMinutes = stayMinutes)
                    )
                }
            } ?: return@launch
            val hasVehicle = _state.value.qrInspection?.qrPass?.vehicle != null
            _state.update { it.copy(qrVehicleVisitId = if (hasVehicle) response.body()?.visit?.id else null) }
            showSuccess(if (hasVehicle) "Entrada por QR registrada. Falta la entrada del vehículo." else "Entrada por QR registrada.")
            onSuccess()
            inspectQr(token)
            loadVisits(1)
        }
    }

    /** Registra la entrada del vehículo que trae el QR, a nombre de la visita que acaba de entrar. */
    fun enterQrVehicle() {
        val visitId = _state.value.qrVehicleVisitId ?: return
        val vehicle = _state.value.qrInspection?.qrPass?.vehicle ?: return
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo registrar la entrada del vehículo") {
                    api.registerVehicleEntry(
                        auth(), RegisterVehicleEntryRequest(plate = vehicle.plate, visitId = visitId, vehicleType = vehicle.type)
                    )
                }
            }?.body()?.let { body ->
                _state.update { it.copy(qrVehicleVisitId = null) }
                val spot = body.vehicleEntry?.spotCode?.let { " en el parqueadero $it" }.orEmpty()
                showSuccess("Entró el vehículo ${vehicle.plate}$spot.")
            }
        }
    }

    fun skipQrVehicle() {
        _state.update { it.copy(qrVehicleVisitId = null) }
    }

    /** Vincula una visita ya registrada al QR y la hace entrar, o registra el reingreso de quien salió. */
    fun enterQrExistingVisit(visit: Visit, successMessage: String) {
        val token = _state.value.scannedToken ?: return
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo registrar el ingreso por QR") {
                    api.enterVisitQr(auth(), token, QrVisitorEntryRequest(visitId = visit.id))
                }
            } ?: return@launch
            showSuccess(successMessage)
            inspectQr(token)
            loadVisits(1)
        }
    }

    fun exitQrVisit(visit: Visit, returningToday: Boolean, onSuccess: () -> Unit) {
        val token = _state.value.scannedToken ?: return
        viewModelScope.launch {
            withBusy {
                attempt("No se pudo registrar la salida QR") {
                    api.exitVisitQr(auth(), token, QrVisitorExitRequest(visit.id, returningToday))
                }
            } ?: return@launch
            showSuccess(
                if (returningToday) "Salida registrada; puede regresar hoy." else "Salida definitiva registrada."
            )
            onSuccess()
            inspectQr(token)
            loadVisits(1)
        }
    }

    companion object {
        /** Lo que lleva el QR de visitas antes del código (igual que en el servidor). */
        const val QR_PREFIX = "DOMUX:"
    }
}
