package com.dracknoval.domux.data

// Los números de la pantalla «Informes» de la administración (GET api/admin/reports/overview).

data class ReportPackages(
    val waiting: Int = 0,
    val delivered: Int = 0,
    val orangeHours: Int = 48,
    val redHours: Int = 72,
    val overOrange: Int = 0,
    val overRed: Int = 0,
    val total: Int = 0
)

data class ReportVisits(
    val inside: Int = 0,
    val enteredToday: Int = 0,
    val pendingApproval: Int = 0,
    // De las visitas que esperan respuesta, las que decide la administración.
    val awaitingAdmin: Int = 0,
    val total: Int = 0
)

data class ReportVehicles(
    val visitorsInside: Int = 0,
    val visitorsOverdue: Int = 0,
    val residentsInside: Int = 0,
    val residentsTotal: Int = 0
)

data class ReportReservations(
    val toApprove: Int = 0,
    val upcomingApproved: Int = 0,
    val today: Int = 0,
    val total: Int = 0
)

data class ReportsOverview(
    val packages: ReportPackages = ReportPackages(),
    val visits: ReportVisits = ReportVisits(),
    val vehicles: ReportVehicles = ReportVehicles(),
    val reservations: ReportReservations = ReportReservations()
)
