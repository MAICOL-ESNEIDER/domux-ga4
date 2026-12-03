package com.dracknoval.domux

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** «Otro» en la estadía de una visita: los días escritos deben ir de 1 a 30. */
class EstadiaDeVisitaTest {
    @Test
    fun los_dias_validos_se_aceptan() {
        assertEquals(1, stayDaysFrom("1"))
        assertEquals(7, stayDaysFrom(" 7 "))
        assertEquals(30, stayDaysFrom("30"))
    }

    @Test
    fun los_dias_fuera_de_rango_o_vacios_no_sirven() {
        assertNull(stayDaysFrom(""))
        assertNull(stayDaysFrom("0"))
        assertNull(stayDaysFrom("31"))
        assertNull(stayDaysFrom("abc"))
        assertNull(stayDaysFrom("-3"))
    }
}
