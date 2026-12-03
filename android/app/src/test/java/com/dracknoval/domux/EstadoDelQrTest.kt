package com.dracknoval.domux

import com.dracknoval.domux.data.qrStatusText
import org.junit.Assert.assertEquals
import org.junit.Test

/** El texto corto del estado de un QR de visitas. */
class EstadoDelQrTest {
    @Test
    fun cada_estado_tiene_su_texto() {
        assertEquals("Vigente", qrStatusText("vigente"))
        assertEquals("Vencido", qrStatusText("vencido"))
        assertEquals("Revocado", qrStatusText("revocado"))
        assertEquals("Todavía no empieza", qrStatusText("por_empezar"))
    }

    @Test
    fun con_un_servidor_viejo_se_usa_si_estaba_revocado() {
        assertEquals("Revocado", qrStatusText(null, revoked = true))
        assertEquals("Vigente", qrStatusText(null, revoked = false))
    }
}
