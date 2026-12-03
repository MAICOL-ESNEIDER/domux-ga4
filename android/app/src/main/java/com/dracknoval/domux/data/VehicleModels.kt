package com.dracknoval.domux.data

// Modelos de la portería vehicular (HU-035 a HU-041). Los nombres de los campos son
// exactamente los que responde el servidor (routes/vehicles.py).

/** Entrada de un vehículo visitante: placa, visita, parqueadero y cuánto lleva adentro. */
data class VisitorVehicleEntryData(
    val id: Int,
    val plate: String,
    val visitId: Int = 0,
    val visitorName: String? = null,
    val residentName: String? = null,
    val apartmentId: Int? = null,
    val apartment: String? = null,
    val spotId: Int? = null,
    val spotCode: String? = null,
    val spotLocation: String? = null,
    val enteredAt: String? = null,
    val exitedAt: String? = null,
    val isInside: Boolean = true,
    val parkedMinutes: Int = 0,
    // Días máximos de parqueo de un visitante (RN-015) y si esta entrada ya los pasó.
    val maxDays: Int = 3,
    val isOverdue: Boolean = false,
    val registeredByName: String? = null,
    val exitedByName: String? = null
)

/** Un parqueadero de visitantes y, si está ocupado, la entrada que lo ocupa (HU-037). */
data class VisitorSpotItem(
    val id: Int,
    val code: String,
    val type: String = "visitante",
    val location: String? = null,
    val apartmentId: Int? = null,
    val apartment: String? = null,
    val isOccupied: Boolean = false,
    val entry: VisitorVehicleEntryData? = null,
    // Parqueadero «para motos»: cuántas hay adentro y cuántas caben (regla «motos por cupo de carro»).
    val forMotos: Boolean = false,
    val motosInside: Int? = null,
    val motosCapacity: Int? = null
)

/** El tablero de parqueaderos de visitantes: libres, ocupados, el sugerido y los que entraron sin parqueadero. */
data class VisitorBoardResponse(
    val spots: List<VisitorSpotItem>? = null,
    val total: Int = 0,
    val free: Int = 0,
    val occupied: Int = 0,
    val suggestedSpotId: Int? = null,
    val withoutSpot: List<VisitorVehicleEntryData>? = null,
    val overdue: Int = 0,
    val maxDays: Int = 3
)

/**
 * Registro de entrada. Sin spotId el servidor toma el primer parqueadero libre;
 * con withoutSpot = true el vehículo entra sin parqueadero (HU-036 y HU-039).
 */
data class RegisterVehicleEntryRequest(
    val plate: String,
    val visitId: Int,
    val spotId: Int? = null,
    val withoutSpot: Boolean? = null,
    // «carro» o «moto»: una moto va primero a un parqueadero «para motos» con cupo.
    val vehicleType: String = "carro"
)

data class VehicleEntryResponse(val message: String? = null, val vehicleEntry: VisitorVehicleEntryData? = null)

data class VehicleEntriesListResponse(
    val vehicleEntries: List<VisitorVehicleEntryData>? = null,
    val page: Int = 1,
    val pageSize: Int = 25,
    val total: Int = 0,
    val totalPages: Int = 1
)

/** Vehículo de un residente, con su apartamento y si está adentro según su último movimiento (HU-040). */
/** Lo que se sabe de una placa que ya entró antes como visitante. */
data class KnownVisitorPlate(
    val plate: String = "",
    val vehicleType: String = "carro",
    val visitorName: String? = null,
    val residentName: String? = null,
    val apartment: String? = null,
    val times: Int = 0
)

data class KnownVisitorPlateResponse(val known: KnownVisitorPlate? = null)

/** Cuántos vehículos de residentes hay en total, adentro y afuera. */
data class ResidentVehicleCounts(val total: Int = 0, val inside: Int = 0, val outside: Int = 0)

data class ResidentVehicleItem(
    val id: Int,
    val plate: String,
    val type: String = "",
    val makeModel: String = "",
    val year: Int = 0,
    val registeredOwner: String = "",
    val color: String? = null,
    val apartmentId: Int? = null,
    val apartment: String? = null,
    val isInside: Boolean = false,
    val lastMovementType: String? = null,
    val lastMovementAt: String? = null
)

data class ResidentVehiclesResponse(val vehicles: List<ResidentVehicleItem>? = null)

/** type es «entrada» o «salida». */
data class VehicleMovementRequest(
    val type: String,
    // El residente del apartamento que lo conduce en este movimiento (opcional).
    val driverId: Int? = null
)

data class VehicleMovementData(
    val id: Int,
    val vehicleId: Int = 0,
    val plate: String = "",
    val type: String = "",
    val createdAt: String? = null,
    val registeredByName: String? = null,
    val driverId: Int? = null,
    val driverName: String? = null
)

/** warning avisa al guardia si el movimiento repite el anterior; el movimiento se guarda igual. */
data class VehicleMovementResponse(
    val message: String? = null,
    val movement: VehicleMovementData? = null,
    val vehicle: ResidentVehicleItem? = null,
    val warning: String? = null
)

// --- Registrar entrada por placa -------------------------------------------------------------

/** Un residente del apartamento del vehículo que puede conducirlo. */
data class PlateDriver(val id: Int, val name: String = "")

/** Una persona ya registrada con el vehículo que todavía no entra: su estado de autorización y su teléfono. */
data class WaitingVisitor(
    val id: Int,
    val visitorName: String = "",
    // «pendiente» o «aprobada».
    val approvalStatus: String = "pendiente",
    val residentName: String? = null,
    val apartment: String? = null,
    val residentPhone: String? = null,
    val vehicleType: String? = null,
    val vehicleSpotId: Int? = null,
    val vehicleWithoutSpot: Boolean = false
)

/**
 * Qué es una placa. kind: «incompleta» (aún no tiene el largo de una placa), «residente», «visitante_adentro»,
 * «visitante_esperando» o «nueva».
 */
data class PlateLookup(
    val plate: String = "",
    val kind: String = "incompleta",
    val vehicle: ResidentVehicleItem? = null,
    val drivers: List<PlateDriver>? = null,
    val entry: VisitorVehicleEntryData? = null,
    val visitors: List<WaitingVisitor>? = null,
    val known: KnownVisitorPlate? = null
)

/** Una persona que llega en el vehículo; todas comparten el vehículo y el parqueadero. */
data class ArrivalPerson(
    val visitorName: String,
    val type: String = "visitante",
    val visitorDocument: String? = null,
    val documentRefused: Boolean = false,
    // Al dar el documento, la persona acepta que se guarde.
    val mediaConsent: Boolean = false
)

data class RegisterArrivalRequest(
    val plate: String,
    val vehicleType: String,
    val residentId: Int,
    val spotId: Int? = null,
    val withoutSpot: Boolean? = null,
    val people: List<ArrivalPerson>
)

data class RegisterArrivalResponse(val message: String? = null, val visits: List<Visit>? = null)
