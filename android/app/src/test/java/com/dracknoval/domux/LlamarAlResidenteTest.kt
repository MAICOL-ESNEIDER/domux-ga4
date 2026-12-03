package com.dracknoval.domux

import com.dracknoval.domux.data.Visit
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class LlamarAlResidenteTest {
    private fun visita(telefono: String?) = Visit(
        id = 1, visitorName = "Pedro Gómez", type = "visitante", createdAt = null,
        residentName = "María Gómez", registeredByName = null, residentPhone = telefono
    )

    @Test
    fun `con telefono el boton llama a ese numero`() {
        assertEquals("3001234567", callablePhone(visita("3001234567")))
    }

    @Test
    fun `sin telefono no hay a quien llamar`() {
        assertNull(callablePhone(visita(null)))
        assertNull(callablePhone(visita("")))
        assertNull(callablePhone(visita("   ")))
    }

    @Test
    fun `una visita de un servidor viejo sin el dato queda sin telefono`() {
        val vieja = Visit(
            id = 2, visitorName = "Ana", type = "visitante", createdAt = null,
            residentName = null, registeredByName = null
        )
        assertNull(callablePhone(vieja))
    }
}
