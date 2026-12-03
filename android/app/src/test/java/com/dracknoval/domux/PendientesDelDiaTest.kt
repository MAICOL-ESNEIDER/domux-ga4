package com.dracknoval.domux

import com.dracknoval.domux.data.AdminSummaryCounts
import com.dracknoval.domux.data.CreateVisitQrPassRequest
import com.dracknoval.domux.data.QrVisitor
import com.dracknoval.domux.data.ReportsOverview
import com.google.gson.Gson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PendientesDelDiaTest {
    @Test
    fun `sin nada pendiente la lista queda vacia`() {
        assertTrue(pendingOfTheDay(AdminSummaryCounts(), 48, 72).isEmpty())
        assertTrue(pendingOfTheDay(null, 48, 72).isEmpty())
    }

    @Test
    fun `solo salen las cosas que tienen algo por atender`() {
        val counts = AdminSummaryCounts(pqrsOpen = 3, pqrsOverdue = 1, reservationsPending = 2, visitsAwaitingAdmin = 1)
        val items = pendingOfTheDay(counts, 48, 72)
        assertEquals(listOf("PQRS abiertas", "Reservas por aprobar", "Visitas por autorizar"), items.map { it.label })
        assertEquals("1 vencidas", items[0].detail)
        assertEquals("pqrs?filter=abierta", items[0].route)
        assertEquals("reservations?filter=pendiente", items[1].route)
        assertEquals("registry?tab=visitas", items[2].route)
    }

    @Test
    fun `los paquetes y vehiculos usan las horas de la unidad y llevan a su lista`() {
        val counts = AdminSummaryCounts(packagesOver48 = 4, packagesOver72 = 2, visitorVehiclesOverdue = 1)
        val items = pendingOfTheDay(counts, 24, 36)
        assertEquals("Paquetes con más de 24 h sin reclamar", items[0].label)
        assertEquals("2 con más de 36 h", items[0].detail)
        assertEquals("registry?tab=paquetes&filter=pendiente", items[0].route)
        assertEquals("vehicles", items[1].route)
    }

    @Test
    fun `por vencer se muestra cuando no hay vencidas`() {
        val items = pendingOfTheDay(AdminSummaryCounts(pqrsOpen = 2, pqrsDueSoon = 2), 48, 72)
        assertEquals("2 por vencer", items.single().detail)
    }

    @Test
    fun `los informes sin datos empiezan en cero`() {
        val overview = ReportsOverview()
        assertEquals(0, overview.packages.total)
        assertEquals(0, overview.visits.awaitingAdmin)
        assertEquals(0, overview.vehicles.visitorsOverdue)
        assertEquals(0, overview.reservations.toApprove)
    }

    @Test
    fun `los informes se leen de lo que manda el servidor`() {
        val json = """{"packages":{"waiting":2,"delivered":5,"orangeHours":48,"redHours":72,"overOrange":1,"overRed":0,"total":7},
            "visits":{"inside":1,"enteredToday":3,"pendingApproval":2,"awaitingAdmin":1,"total":9},
            "vehicles":{"visitorsInside":1,"visitorsOverdue":0,"residentsInside":4,"residentsTotal":10},
            "reservations":{"toApprove":2,"upcomingApproved":3,"today":1,"total":8}}"""
        val overview = Gson().fromJson(json, ReportsOverview::class.java)
        assertEquals(7, overview.packages.total)
        assertEquals(1, overview.visits.awaitingAdmin)
        assertEquals(4, overview.vehicles.residentsInside)
        assertEquals(1, overview.reservations.today)
    }

    @Test
    fun `el QR a nombre de un residente lleva su numero y el del residente normal no`() {
        val visitors = listOf(QrVisitor("Ana Pérez", "12345678"))
        val assisted = CreateVisitQrPassRequest(validFrom = "2026-12-03", validUntil = "2026-12-03", maxPeople = 1, visitors = visitors, residentId = 7)
        assertTrue(Gson().toJson(assisted).contains("\"residentId\":7"))
        val own = CreateVisitQrPassRequest(validFrom = "2026-12-03", validUntil = "2026-12-03", maxPeople = 1, visitors = visitors)
        assertNull(own.residentId)
        assertFalse(Gson().toJson(own).contains("residentId"))
    }

    @Test
    fun `el estado de ayudar a un residente empieza sin avisos`() {
        val state = AssistUiState()
        assertFalse(state.busy)
        assertEquals("", state.message)
    }
}
