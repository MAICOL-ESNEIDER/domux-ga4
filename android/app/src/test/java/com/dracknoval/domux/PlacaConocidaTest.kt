package com.dracknoval.domux

import com.dracknoval.domux.data.KnownVisitorPlate
import com.dracknoval.domux.data.ResidentVehicleCounts
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PlacaConocidaTest {
    @Test
    fun `los contadores empiezan en cero`() {
        val counts = ResidentVehicleCounts()
        assertEquals(0, counts.total)
        assertEquals(0, counts.inside)
        assertEquals(0, counts.outside)
    }

    @Test
    fun `una placa conocida trae tipo y veces`() {
        val known = KnownVisitorPlate(plate = "MOT45D", vehicleType = "moto", times = 2)
        assertEquals("moto", known.vehicleType)
        assertEquals(2, known.times)
        assertNull(known.apartment)
    }
}
