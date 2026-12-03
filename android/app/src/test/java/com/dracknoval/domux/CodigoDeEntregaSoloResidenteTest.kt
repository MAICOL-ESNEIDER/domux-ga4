package com.dracknoval.domux

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CodigoDeEntregaSoloResidenteTest {
    @Test
    fun `el residente ve el boton mientras el paquete espera en porteria`() {
        assertTrue(canGeneratePickupCode(isResident = true, status = "pendiente", isDeleted = false))
    }

    @Test
    fun `el administrador y el guardia no lo ven`() {
        // Para ellos Session.isResident es falso, sea cual sea el estado del paquete.
        for (status in listOf("pendiente", "por_llegar", "entregado")) {
            assertFalse(canGeneratePickupCode(isResident = false, status = status, isDeleted = false))
        }
    }

    @Test
    fun `el residente no lo ve si el paquete ya se entrego, no ha llegado o esta archivado`() {
        assertFalse(canGeneratePickupCode(true, "entregado", false))
        assertFalse(canGeneratePickupCode(true, "por_llegar", false))
        assertFalse(canGeneratePickupCode(true, "pendiente", true))
    }
}
