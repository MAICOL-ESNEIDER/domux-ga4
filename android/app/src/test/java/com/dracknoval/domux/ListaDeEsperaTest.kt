package com.dracknoval.domux

import com.dracknoval.domux.data.DayReservation
import com.dracknoval.domux.data.WaitlistEntry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ListaDeEsperaTest {
    @Test
    fun `un lugar en la lista de espera guarda zona, dia y horario`() {
        val entry = WaitlistEntry(id = 1, commonAreaId = 2, commonAreaName = "Salón social", date = "2026-12-10", timeSlot = "10:00-12:00")
        assertEquals("Salón social", entry.commonAreaName)
        assertEquals("10:00-12:00", entry.timeSlot)
    }

    @Test
    fun `una reserva del dia puede venir sin personas`() {
        val item = DayReservation(id = 5, timeSlot = "14:00-16:00")
        assertNull(item.attendees)
        assertNull(item.residentName)
    }

    @Test
    fun `el estado de reservas empieza con la lista de espera vacia`() {
        val state = ReservationsUiState()
        assertEquals(0, state.waitlist.size)
        assertEquals(0, state.dayReservations.size)
    }
}
