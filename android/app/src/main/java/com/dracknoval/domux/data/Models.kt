package com.dracknoval.domux.data

data class LoginRequest(val email: String, val password: String)

data class UserData(
    val id: Int,
    val name: String,
    val email: String,
    val role: String,
    val apartment: String?,
    val apartmentNumber: Int? = null,
    val lastName: String? = "",
    val fullName: String? = null,
    val phone: String? = "",
    val documentId: String? = "",
    val occupancyType: String? = "propietario",
    val isActive: Boolean = true,
    val createdAt: String? = null,
    val socialNetworks: String? = "",
    // Cambió su correo o su teléfono y la administración todavía no lo verificó.
    val contactPendingVerification: Boolean = false,
    val dataProcessingConsent: Boolean = false,
    val firstName: String? = null,
    val birthDate: String? = null,
    val age: Int? = null,
    val isMinor: Boolean = false,
    val parentalConsent: Boolean = false,
    // El apartamento es una llave a la estructura de la unidad (HU-017); `apartment` es su texto.
    val apartmentId: Int? = null,
    // Solo los guardias tienen PIN para cambiar de turno (HU-010).
    val hasPin: Boolean = false,
    // El administrador le restableció la contraseña: al entrar debe poner una propia.
    val mustChangePassword: Boolean = false,
    // Todavía no aceptó los textos legales (o cambiaron desde que los aceptó): debe aceptarlos para seguir.
    val legalAcceptanceRequired: Boolean = false,
    val legalAcceptedAt: String? = null
)

data class LoginResponse(val message: String?, val token: String?, val user: UserData?)
data class UserDataResponse(val message: String? = null, val user: UserData?)
data class PushTokenRequest(val token: String, val deviceId: String)
data class CreateUserRequest(
    val name: String,
    val email: String,
    val password: String,
    val role: String,
    val apartmentId: Int?,
    val lastName: String = "",
    val phone: String = "",
    val documentId: String = "",
    val occupancyType: String = "propietario",
    val dataProcessingConsent: Boolean = false,
    val birthDate: String? = null,
    val parentalConsent: Boolean? = null
)
data class UpdateUserRequest(
    val name: String? = null,
    val lastName: String? = null,
    val email: String? = null,
    val phone: String? = null,
    val documentId: String? = null,
    val role: String? = null,
    val apartmentId: Int? = null,
    val occupancyType: String? = null,
    val isActive: Boolean? = null,
    val dataProcessingConsent: Boolean? = null,
    val birthDate: String? = null,
    val parentalConsent: Boolean? = null,
    // true: la administración ya revisó el correo o el teléfono que cambió el residente.
    val contactVerified: Boolean? = null
)
data class ResetPasswordRequest(val password: String)
data class ChangeOwnPasswordRequest(val currentPassword: String, val newPassword: String)

// PIN de 4 dígitos del guardia (HU-010): el administrador lo asigna y el guardia lo usa en la tablet.
data class SetPinRequest(val pin: String)
data class GuardOption(val id: Int, val name: String)
data class GuardsListResponse(val guards: List<GuardOption>?)
data class GuardShiftRequest(val guardId: Int, val pin: String)
data class GuardShiftResponse(val message: String?, val token: String?, val user: UserData?)
data class CreateUserResponse(val message: String?, val user: UserData?)
data class UsersListResponse(
    val users: List<UserData>?,
    val page: Int = 1,
    val pageSize: Int = 25,
    val total: Int = 0,
    val totalPages: Int = 0
)

data class ResidentProfileUpdateRequest(
    val phone: String? = null,
    val email: String? = null,
    // Obligatoria cuando cambia el correo o el teléfono.
    val currentPassword: String? = null
)

data class HouseholdMemberData(
    val id: Int? = null,
    val name: String,
    val lastName: String? = null,
    val documentId: String,
    val birthDate: String,
    val phone: String? = null,
    val relationship: String,
    val otherRelationship: String? = null
)

/** Nombre y apellido del integrante; si no tiene apellido, solo el nombre. */
val HouseholdMemberData.fullName: String
    get() = listOfNotNull(name, lastName?.takeIf(String::isNotBlank)).joinToString(" ")

data class PetData(
    val id: Int? = null,
    val name: String,
    val species: String,
    val breed: String,
    val ageYears: Int,
    // Vacunación y desparasitación al día, con la fecha de la última (RN-028).
    val vaccinesUpToDate: Boolean = false,
    val lastVaccinationDate: String? = null,
    val dewormingUpToDate: Boolean = false,
    val lastDewormingDate: String? = null
)

/** Resumen de la salud de la mascota para mostrarlo en una línea. */
val PetData.healthSummary: String
    get() {
        val vaccines = if (vaccinesUpToDate) "vacunas al día" else "vacunas pendientes"
        val deworming = if (dewormingUpToDate) "desparasitación al día" else "desparasitación pendiente"
        return "$vaccines · $deworming"
    }

data class VehicleData(
    val id: Int? = null,
    val plate: String,
    val type: String,
    val makeModel: String,
    val year: Int,
    val registeredOwner: String,
    val color: String? = null
)

data class UnitResidentData(
    val id: Int,
    val name: String,
    val occupancyType: String?
)

data class ResidentialUnitData(
    val id: Int? = null,
    val apartment: String,
    val residents: List<UnitResidentData> = emptyList(),
    val parkingIdentifier: String? = null,
    val storageIdentifier: String? = null,
    val petInsurance: Boolean = false,
    val petInsurer: String? = null,
    val members: List<HouseholdMemberData> = emptyList(),
    val pets: List<PetData> = emptyList(),
    val vehicles: List<VehicleData> = emptyList()
)

data class ResidentialUnitResponse(val unit: ResidentialUnitData?)
// El parqueadero y el cuarto útil ya no se guardan aquí: se asignan en la estructura de la unidad.
data class SaveResidentialUnitRequest(
    val apartment: String,
    val petInsurance: Boolean = false,
    val petInsurer: String? = null,
    val members: List<HouseholdMemberData> = emptyList(),
    val pets: List<PetData> = emptyList(),
    val vehicles: List<VehicleData> = emptyList()
)
data class ResidentSummary(
    val id: Int,
    val name: String,
    val apartment: String?,
    val email: String? = "",
    val phone: String? = "",
    val occupancyType: String? = "propietario",
    val birthDate: String? = null,
    val age: Int? = null,
    val isMinor: Boolean = false,
    val parentalConsent: Boolean = false
)
// «more» dice si hay más resultados de los que llegaron: hay que escribir más para encontrarlo.
data class ResidentsListResponse(val residents: List<ResidentSummary>?, val more: Boolean = false)
data class ResidentContactResponse(val resident: ResidentSummary?)

/**
 * Comunicado de la administración. Lleva categoría (HU-058), a veces torre (HU-061) y fecha de
 * vencimiento (HU-060). Los anteriores a esas historias no traen categoría.
 */
data class Announcement(
    val id: Int,
    val title: String,
    val message: String,
    val createdAt: String?,
    val authorName: String?,
    val eventDate: String? = null,
    val eventTime: String? = null,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    val category: String? = null,
    val categoryLabel: String? = null,
    val towerId: Int? = null,
    val towerName: String? = null,
    val expiresAt: String? = null,
    val isExpired: Boolean = false,
    // Solo el residente tiene comunicados sin leer (HU-059).
    val isRead: Boolean = false,
    // Solo la administración ve cuántos apartamentos lo leyeron y de cuántos (HU-062).
    val readApartments: Int? = null,
    val totalApartments: Int? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class AnnouncementsListResponse(
    val announcements: List<Announcement>?,
    val page: Int = 1,
    val pageSize: Int = 50,
    val total: Int = 0,
    val totalPages: Int = 1,
    // Cuántos comunicados vigentes le faltan por leer al residente.
    val unreadCount: Int = 0
)
data class CreateAnnouncementRequest(
    val title: String,
    val message: String,
    // Una de las categorías: mantenimiento, urgente, asamblea, seguridad, zonas_comunes u otra.
    val category: String,
    // Con «otra», el nombre del tipo que escribe la administración.
    val categoryLabel: String? = null,
    // Sin torre, el comunicado es para toda la unidad.
    val towerId: Int? = null,
    // Último día vigente (AAAA-MM-DD); sin fecha, nunca vence.
    val expiresAt: String? = null,
    val eventDate: String? = null,
    val eventTime: String? = null,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class CreateAnnouncementResponse(val message: String?, val announcement: Announcement?)
data class AnnouncementReadResponse(
    val message: String?,
    val announcement: Announcement?,
    val unreadCount: Int = 0
)

/**
 * Documento de la unidad (DEC-032): el manual de convivencia, las reglas, los presupuestos aprobados,
 * los históricos de gastos, las actas... La lista no trae el archivo: se pide aparte al abrirlo
 * (`api/documents/{id}/file`). Cada persona recibe solo los documentos que la administración le marcó.
 */
data class UnitDocument(
    val id: Int,
    val title: String,
    val description: String? = null,
    // Una de las llaves de los tipos que manda el servidor (convivencia, reglas, presupuesto, gastos, actas u otro).
    val category: String? = null,
    val categoryLabel: String? = null,
    val fileName: String? = null,
    val mimeType: String? = null,
    // «pdf» o «image»: así se muestra.
    val kind: String? = null,
    val sizeBytes: Int = 0,
    // Cambia solo cuando cambia el archivo; sirve para no descargarlo dos veces.
    val version: String? = null,
    val createdAt: String? = null,
    val uploadedByName: String? = null,
    // Solo la administración recibe a quién se lo muestra: propietario, arrendatario, residente o guardia.
    val visibleTo: List<String>? = null
)
data class DocumentOption(val key: String, val label: String)
data class DocumentsListResponse(
    val documents: List<UnitDocument>?,
    val categories: List<DocumentOption>? = null,
    val audiences: List<DocumentOption>? = null
)

data class Pqrs(
    val id: Int,
    val subject: String,
    val message: String,
    val status: String,
    val adminResponse: String?,
    val createdAt: String?,
    val residentName: String?,
    val residentId: Int? = null,
    val category: String? = "Petición",
    val incidentDate: String? = null,
    val incidentTime: String? = null,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    val apartment: String? = null,
    val createdByAdminId: Int? = null,
    val createdByAdministration: Boolean = false,
    val messages: List<PqrsMessageItem>? = null,
    val satisfactionRating: Int? = null,
    val satisfactionComment: String? = null,
    val satisfactionUpdatedAt: String? = null,
    val isArchived: Boolean = false,
    val archivedAt: String? = null,
    // Número único de la PQRS, como «PQRS-2026-000123» (HU-072).
    val radicado: String? = null,
    // Semáforo del plazo (HU-073): «verde», «amarillo» o «rojo»; sin valor si ya está resuelta.
    val semaphore: String? = null,
    // Días hábiles que faltan para vencer; negativo si ya venció.
    val daysRemaining: Int? = null,
    // Último día para responder (AAAA-MM-DD).
    val dueDate: String? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class PqrsMessageItem(
    val id: Int,
    val pqrsId: Int,
    val authorId: Int?,
    val authorName: String?,
    val authorRole: String,
    val message: String?,
    val mediaUrl: String?,
    val mediaType: String?,
    val createdAt: String?,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class PqrsListResponse(val pqrs: List<Pqrs>?)
data class CreatePqrsRequest(
    val subject: String,
    val message: String,
    val category: String = "Petición",
    val incidentDate: String? = null,
    val incidentTime: String? = null,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    val residentId: Int? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class CreatePqrsResponse(val message: String?, val pqrs: Pqrs?)
data class RespondPqrsRequest(
    val status: String,
    val adminResponse: String,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class AddPqrsMessageRequest(
    val message: String? = null,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class RatePqrsRequest(val rating: Int, val comment: String? = null)
data class BatchRespondPqrsRequest(
    val pqrsIds: List<Int>,
    val status: String,
    val message: String,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class BatchRespondPqrsResponse(
    val message: String?,
    val updatedCount: Int,
    val pqrsIds: List<Int>
)

/**
 * Zona común con sus reglas de reserva (HU-055): horario, aforo, anticipación, plazo de
 * cancelación y límite semanal. La administración las ajusta; la app las muestra y las respeta.
 */
data class CommonArea(
    val id: Int,
    val name: String,
    val openTime: String? = null,
    val closeTime: String? = null,
    val slotMinutes: Int = 0,
    // Las franjas del día, como «08:00-10:00», según el horario de la zona.
    val slots: List<String>? = null,
    // Máximo de personas; sin valor, la zona no lleva aforo.
    val capacity: Int? = null,
    val minAdvanceDays: Int = 0,
    val maxAdvanceDays: Int = 0,
    val cancelDeadlineDays: Int = 0,
    val weeklyLimit: Int = 0,
    // Día de la semana en que cierra por mantenimiento (0 es lunes); sin valor, no cierra.
    val maintenanceWeekday: Int? = null,
    // Cuántas franjas seguidas se reservan de una vez y si se puede el día completo (HU-055).
    val maxConsecutiveSlots: Int = 1,
    val allowFullDay: Boolean = false,
    // El rango del día completo, como «08:00-22:00».
    val fullDaySlot: String? = null,
    // false si la administración cerró la zona (por una falla, por ejemplo): no recibe reservas nuevas.
    // Si el servidor no lo manda, se entiende que está abierta.
    val isOpen: Boolean? = null,
    // Por qué la cerró la administración; lo escribe ella y lo leen los residentes.
    val closedReason: String? = null
) {
    /** true si la administración cerró la zona. */
    val isClosed: Boolean
        get() = isOpen == false
}
data class CommonAreasListResponse(val areas: List<CommonArea>?)
data class Reservation(
    val id: Int,
    val commonAreaId: Int,
    val commonAreaName: String?,
    val date: String,
    val timeSlot: String,
    val status: String,
    val residentName: String?,
    val residentId: Int? = null,
    val apartment: String? = null,
    val createdByAdminId: Int? = null,
    val createdByAdministration: Boolean = false,
    val messages: List<ReservationMessageItem>? = null,
    val isArchived: Boolean = false,
    val archivedAt: String? = null,
    val requestedByMinor: Boolean = false,
    // Cuántas personas asistirán, si quien reservó lo dijo.
    val attendees: Int? = null,
    // Último día en que el residente puede cancelar (AAAA-MM-DD) y si todavía está a tiempo.
    val cancelUntil: String? = null,
    val canCancel: Boolean = false
)
data class ReservationMessageItem(
    val id: Int,
    val reservationId: Int,
    val authorId: Int?,
    val authorName: String?,
    val authorRole: String,
    val message: String?,
    val mediaUrl: String?,
    val mediaType: String?,
    val createdAt: String?,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class ReservationsListResponse(val reservations: List<Reservation>?)
/** Un horario ocupado que el residente espera por si se libera. */
data class WaitlistEntry(
    val id: Int,
    val commonAreaId: Int,
    val commonAreaName: String? = null,
    val date: String,
    val timeSlot: String
)

data class WaitlistResponse(val waitlist: List<WaitlistEntry>? = null)

data class JoinWaitlistRequest(val commonAreaId: Int, val date: String, val timeSlot: String)

data class JoinWaitlistResponse(val message: String? = null, val waitlistEntry: WaitlistEntry? = null)

/** Una reserva confirmada vista desde portería o administración, en la lista «de hoy». */
data class DayReservation(
    val id: Int,
    val commonAreaName: String? = null,
    val timeSlot: String,
    val attendees: Int? = null,
    val residentName: String? = null,
    val apartment: String? = null
)

data class ReservationDayResponse(val date: String? = null, val reservations: List<DayReservation>? = null)

data class CreateReservationRequest(
    val commonAreaId: Int,
    val date: String,
    val timeSlot: String,
    val residentId: Int? = null,
    val message: String? = null,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    val attendees: Int? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class AddReservationMessageRequest(
    val message: String? = null,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    // Quien subió el archivo decide si los demás lo pueden descargar.
    val mediaDownloadable: Boolean = false
)
data class ReservationCalendarResponse(
    val commonAreaId: Int,
    val year: Int,
    val month: Int,
    // Días en que ya no queda ninguna franja libre.
    val blockedDates: List<String>?,
    // Días en que la zona cierra por mantenimiento.
    val closedDates: List<String>? = null
)
data class CreateReservationResponse(val message: String?, val reservation: Reservation?)
data class ReservationAvailabilityResponse(
    val commonAreaId: Int,
    val date: String,
    val availableSlots: List<String>?,
    val occupiedSlots: List<String>?,
    // La zona está cerrada ese día (por mantenimiento) o la administración la cerró.
    val closed: Boolean = false,
    // El motivo con que la administración cerró la zona; nulo si el cierre es solo por mantenimiento.
    val zoneClosedReason: String? = null,
    // Las reglas para elegir varias franjas seguidas o el día completo.
    val slotMinutes: Int = 0,
    val maxConsecutiveSlots: Int = 1,
    val allowFullDay: Boolean = false,
    val fullDaySlot: String? = null
)
data class UpdateReservationStatusRequest(val status: String)

data class PackageItem(
    val id: Int,
    val description: String?,
    val status: String,
    val createdAt: String?,
    val deliveredAt: String?,
    val residentName: String?,
    val registeredByName: String?,
    val residentId: Int? = null,
    val apartment: String? = null,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    val eventDate: String? = null,
    val eventTime: String? = null,
    val deliveredTo: String? = null,
    // Quién lo recogió: su documento y si fue el propietario (null en entregas anteriores a este dato).
    val deliveredToDocument: String? = null,
    val deliveredToOwner: Boolean? = null,
    // Recordatorios al dueño (cada 8 horas durante 3 días). callResident: ya se avisó todas las veces o
    // está en rojo, y la portería debe llamarlo; residentPhone es el número para hacerlo.
    val remindersSent: Int = 0,
    val callResident: Boolean = false,
    val residentPhone: String? = null,
    val isDeleted: Boolean = false,
    val deletedAt: String? = null,
    // Transportadora y número de guía (HU-047).
    val carrier: String? = null,
    val trackingNumber: String? = null,
    // Cuándo llegó a la portería y cuántas horas lleva sin reclamar; claimAlert es
    // «naranja» (más de 48 h), «rojo» (más de 72 h) o null (HU-049, RN-018).
    val arrivedAt: String? = null,
    val hoursWaiting: Int? = null,
    val claimAlert: String? = null,
    // El residente ya generó un código de entrega que sigue vigente (HU-048).
    val hasPickupCode: Boolean = false,
    // Paquete de la unidad: lo espera la administración, no un residente.
    val forUnit: Boolean = false
)
data class PackagesListResponse(val packages: List<PackageItem>?, val total: Int = 0)
data class RegisterPackageRequest(
    // Vacío cuando la administración registra un paquete de la unidad (repuestos, materiales, plantas...).
    val residentId: Int?,
    val description: String?,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    val eventDate: String? = null,
    val eventTime: String? = null,
    val status: String = "pendiente",
    val carrier: String? = null,
    val trackingNumber: String? = null
)
data class RegisterPackageResponse(val message: String?, val packageItem: PackageItem?)
// pickupCode es el PIN de 6 dígitos o el texto del QR del código de entrega (HU-048).
// receivedByOwner: true si lo recoge el propietario (nombre y documento opcionales); false si lo recoge
// otra persona (nombre y documento obligatorios).
data class DeliverPackageRequest(
    val receivedBy: String,
    val pickupCode: String? = null,
    val receivedByOwner: Boolean? = null,
    val receivedDocument: String? = null
)
data class UpdatePackageStatusRequest(val status: String)

// Código de entrega: el QR y el PIN solo llegan cuando el residente lo genera (HU-048).
data class PickupCodeData(val qrData: String, val pin: String)
data class PickupCodeResponse(
    val message: String?,
    val pickupCode: PickupCodeData?,
    val packageItem: PackageItem?
)
data class PickupLookupRequest(val code: String)
data class PickupLookupResponse(val packageItem: PackageItem?)

data class Visit(
    val id: Int,
    val visitorName: String,
    val type: String,
    val createdAt: String?,
    val residentName: String?,
    val registeredByName: String?,
    val residentId: Int? = null,
    val apartment: String? = null,
    val visitorDocument: String? = "",
    // true si el guardia pidió el documento y la persona no lo quiso dar.
    val documentRefused: Boolean = false,
    val visitorPhotoUrl: String? = null,
    val visitorPhotoType: String? = null,
    val mediaConsent: Boolean = false,
    val description: String? = null,
    val approvalStatus: String = "pendiente",
    val authorizationMethod: String? = null,
    val enteredAt: String? = null,
    val exitedAt: String? = null,
    val exitReturning: Boolean = false,
    val qrPassId: Int? = null,
    val events: List<VisitEvent>? = null,
    // Estadía que el guardia anotó (en minutos), cuánto lleva adentro y si ya se pasó (HU-031).
    val expectedStayMinutes: Int? = null,
    val insideMinutes: Int? = null,
    val isOverstay: Boolean = false,
    // Visita de la unidad: un técnico o contratista que la administración espera para las zonas comunes.
    val forUnit: Boolean = false,
    val expectedDate: String? = null,
    val expectedTime: String? = null,
    // A quién viene: «residente», «administracion» o «unidad» (null en servidores viejos = residente).
    val destination: String? = null,
    // Teléfono del residente para que el guardia lo llame; solo viene en las visitas pendientes de un apartamento.
    val residentPhone: String? = null
)
/** Lo que la administración envía para anunciar a un técnico o contratista. */
data class ExpectedVisitRequest(
    val visitorName: String,
    val description: String,
    val expectedDate: String,
    val expectedTime: String? = null,
    val visitorDocument: String? = null
)
data class ExpectedVisitsResponse(val visits: List<Visit>?)
data class VisitsListResponse(
    val visits: List<Visit>?,
    val page: Int = 1,
    val pageSize: Int = 50,
    val total: Int = 0,
    val totalPages: Int = 1
)
data class VisitEvent(
    val id: Int,
    val type: String,
    val method: String,
    val actorName: String?,
    val returningToday: Boolean,
    val createdAt: String?
)
data class RegisterVisitRequest(
    // Solo cuando la visita va a un residente; a la administración y a la unidad no lleva residente.
    val residentId: Int? = null,
    val destination: String? = null,
    val visitorName: String,
    val type: String,
    val visitorDocument: String? = null,
    val documentRefused: Boolean = false,
    val mediaConsent: Boolean = false,
    val mediaUrl: String? = null,
    val mediaType: String? = null,
    val description: String? = null,
    val expectedStayMinutes: Int? = null
)
data class RegisterVisitResponse(val message: String?, val visit: Visit?)
// El cuerpo de la entrada es opcional: solo trae la estadía prevista si el guardia la anota ahora.
data class VisitEntryRequest(val expectedStayMinutes: Int? = null)
data class VisitDecisionRequest(val decision: String)
data class VisitExitRequest(val returningToday: Boolean)
data class VisitQrPass(
    val id: Int,
    val residentId: Int,
    val validFrom: String,
    val validUntil: String,
    val maxPeople: Int,
    val registeredPeople: Int,
    val remainingPeople: Int,
    val revoked: Boolean,
    val token: String? = null,
    val qrData: String? = null,
    // Los nombres que el residente escribió al crear el QR (HU-033).
    val visitorNames: List<String>? = null,
    // El vehículo en el que llegan, si el residente lo anotó.
    val vehicle: QrVehicle? = null,
    // Nombre que el residente le puso al QR y si lo guardó aparte.
    val label: String? = null,
    val archived: Boolean = false,
    // «vigente», «por_empezar», «vencido» o «revocado» (null en servidores viejos).
    val status: String? = null,
    // Las personas del QR con su estado: pendiente, dentro o salió.
    val people: List<QrPerson>? = null
)
/** Una persona de un QR: su nombre, el documento que anotó el residente y si ya entró o salió. */
data class QrPerson(
    val name: String,
    val document: String? = null,
    val status: String = "pendiente",
    val visitId: Int? = null
)
/** Texto corto del estado de un QR para mostrarlo en la lista y en la portería. */
fun qrStatusText(status: String?, revoked: Boolean = false): String = when {
    status == "revocado" || (status == null && revoked) -> "Revocado"
    status == "vencido" -> "Vencido"
    status == "por_empezar" -> "Todavía no empieza"
    else -> "Vigente"
}
/** El vehículo del QR: «carro» o «moto», placa y, si se anotaron, marca y color. */
data class QrVehicle(val type: String = "carro", val plate: String, val brand: String? = null, val color: String? = null) {
    fun describe(): String =
        listOfNotNull(if (type == "moto") "Moto" else "Carro", plate, brand, color).joinToString(" · ")
}
data class VisitQrPassListResponse(val qrPasses: List<VisitQrPass>?)
data class CreateVisitQrPassRequest(
    // Nombre para reconocer el QR (opcional).
    val label: String? = null,
    val validFrom: String,
    val validUntil: String,
    val maxPeople: Int,
    val visitorNames: List<String>? = null,
    // Cada persona con nombre y apellido y su documento: la portería lo compara al llegar.
    val visitors: List<QrVisitor>? = null,
    // Si vienen en vehículo (opcional).
    val vehicle: QrVehicle? = null,
    // Solo la administración: el residente a cuyo nombre se crea el QR («Ayudar a un residente»).
    val residentId: Int? = null
)
data class QrVisitor(val name: String, val document: String? = null)
data class VisitQrPassResponse(val qrPass: VisitQrPass?)
data class VisitQrInspectionResponse(
    val qrPass: VisitQrPass?,
    val residentName: String?,
    val apartment: String?,
    val inside: List<Visit>?,
    val canRegister: Boolean = false,
    val registeredVisits: List<Visit>? = null,
    val linkableVisits: List<Visit>? = null,
    // Los nombres del QR que todavía no tienen una visita registrada (HU-033).
    val pendingVisitorNames: List<String>? = null,
    // Los mismos, con el documento que anotó el residente: el guardia lo compara con el de la persona.
    val pendingVisitors: List<QrVisitor>? = null
)
data class QrVisitorEntryRequest(
    val visitorName: String? = null,
    val visitId: Int? = null,
    val expectedStayMinutes: Int? = null
)
data class QrVisitorExitRequest(val visitId: Int, val returningToday: Boolean)
data class QrLabelRequest(val label: String?)
data class QrArchiveRequest(val archived: Boolean)
// Sin fechas, un QR vencido se reactiva desde hoy con la misma duración.
data class QrReactivateRequest(val validFrom: String? = null, val validUntil: String? = null)

data class NotificationItem(
    val id: Int,
    val userId: Int,
    val title: String,
    val message: String,
    val type: String,
    val isRead: Boolean,
    val createdAt: String?
)
data class NotificationsListResponse(val notifications: List<NotificationItem>?)
data class NotificationResponse(val message: String?, val notification: NotificationItem?)
data class ReadAllNotificationsResponse(val message: String?, val updatedCount: Int?)

// --- Documentos legales (política de datos, términos, cookies...): son públicos, se leen sin iniciar sesión ---
data class LegalDocumentSummary(
    val slug: String,
    val title: String,
    val summary: String,
    // «pendiente»: todavía no tiene su texto final; «vigente»: ya está publicado y rige.
    val status: String,
    val version: String?,
    // El día desde el que rige, como AAAA-MM-DD; viene vacío mientras está pendiente.
    val effectiveFrom: String?,
    // Roles a los que va dirigido («RESIDENT», «GUARD», «ADMIN»); vacío = para todos.
    val audience: List<String>? = null
)
data class LegalDocumentsResponse(val documents: List<LegalDocumentSummary>?)

// Pantalla «Acepto»: qué textos debe aceptar la persona y en qué versión. «version» se manda de vuelta al aceptar.
data class LegalAcceptanceStatus(
    val required: Boolean = false,
    val version: String = "",
    val acceptedAt: String? = null,
    val documents: List<LegalDocumentSummary>? = null
)
data class AcceptLegalRequest(val accepted: Boolean, val version: String)

// Un trozo del texto. «type» es heading (título), paragraph (párrafo) o list (lista) y cada clase
// trae solo sus datos: heading → level y text; paragraph → text; list → ordered e items.
data class LegalBlock(
    val type: String,
    val level: Int?,
    val text: String?,
    val ordered: Boolean?,
    val items: List<String>?
)
data class LegalDocument(
    val slug: String,
    val title: String,
    val summary: String,
    val status: String,
    val version: String?,
    val effectiveFrom: String?,
    val blocks: List<LegalBlock>?
)

// --- Inicio de la administración (HU-081): lo pendiente de hoy ---
data class AdminSummaryCounts(
    val pqrsOpen: Int = 0,
    val pqrsOverdue: Int = 0,
    val pqrsDueSoon: Int = 0,
    val reservationsPending: Int = 0,
    // Pasaron las horas del aviso naranja y del rojo de la unidad (48 y 72 por defecto, ver UnitRules).
    val packagesOver48: Int = 0,
    val packagesOver72: Int = 0,
    val unreadNotifications: Int = 0,
    // Vehículos de visitantes adentro y los que ya pasaron el tiempo máximo de parqueo.
    val visitorVehiclesInside: Int = 0,
    val visitorVehiclesOverdue: Int = 0,
    // Visitas que vienen a la administración o a la unidad y esperan su decisión.
    val visitsAwaitingAdmin: Int = 0
)
data class AdminUrgentPqrs(
    val id: Int,
    val radicado: String?,
    val subject: String?,
    val category: String?,
    val residentName: String?,
    val apartment: String?,
    // «verde», «amarillo» o «rojo», y cuántos días hábiles le quedan (negativo si ya venció).
    val semaphore: String?,
    val daysRemaining: Int?
)
data class AdminPendingReservation(
    val id: Int,
    val commonAreaName: String?,
    val date: String?,
    val timeSlot: String?,
    val attendees: Int?,
    val residentName: String?,
    val apartment: String?
)
data class AdminSummaryResponse(
    val counts: AdminSummaryCounts?,
    val urgentPqrs: List<AdminUrgentPqrs>?,
    val pendingReservations: List<AdminPendingReservation>?
)

// Algunos errores traen datos para actuar: el parqueadero libre que se sugiere cuando el elegido
// ya estaba ocupado, o que ya no queda ninguno libre (HU-039).
data class ErrorResponse(
    val error: String?,
    val noFreeSpots: Boolean? = null,
    val suggestedSpot: ParkingSpotData? = null
)

/** Lee los datos extra de un error; null si el cuerpo no se entiende. */
fun detalleDeError(cuerpoError: String?): ErrorResponse? = try {
    com.google.gson.Gson().fromJson(cuerpoError, ErrorResponse::class.java)
} catch (_: Exception) {
    null
}

fun mensajeDeError(codigo: Int, cuerpoError: String?): String {
    val detalle = try {
        com.google.gson.Gson().fromJson(cuerpoError, ErrorResponse::class.java)?.error
    } catch (_: Exception) {
        null
    }
    return when (codigo) {
        401 -> detalle ?: "Tu sesión venció o las credenciales no son válidas. Inicia sesión de nuevo."
        403 -> detalle ?: "No tienes permiso para hacer esta acción."
        404 -> detalle ?: "No se encontró lo que buscabas."
        409 -> detalle ?: "Ya existe un registro con esos datos."
        else -> detalle ?: "Ocurrió un error (código $codigo)."
    }
}
