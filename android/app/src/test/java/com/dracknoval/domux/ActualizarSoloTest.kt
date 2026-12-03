package com.dracknoval.domux

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test

/** La actualización automática: cada acción que sale bien avisa, y la lista a la vista se pone al día en silencio. */
class ActualizarSoloTest {
    @Before
    fun limpiar() {
        ScreenRefresh.silentHandler = null
    }

    @After
    fun dejarLimpio() {
        ScreenRefresh.silentHandler = null
    }

    @Test
    fun una_accion_que_sale_bien_sube_el_contador() {
        val antes = ScreenRefresh.changeTick
        ScreenRefresh.noteChange()
        ScreenRefresh.noteChange()
        assertEquals(antes + 2, ScreenRefresh.changeTick)
    }

    @Test
    fun sin_pantalla_que_se_actualice_no_pasa_nada() {
        ScreenRefresh.runSilent()
    }

    @Test
    fun la_pantalla_a_la_vista_se_actualiza_en_silencio() {
        var veces = 0
        ScreenRefresh.silentHandler = { veces++ }
        ScreenRefresh.runSilent()
        assertEquals(1, veces)
    }

    @Test
    fun no_se_repite_si_acaba_de_actualizarse() {
        var veces = 0
        ScreenRefresh.silentHandler = { veces++ }
        ScreenRefresh.runSilent()
        ScreenRefresh.runSilent(minGapMs = 60_000L)
        assertEquals(1, veces)
    }

    @Test
    fun la_actualizacion_en_silencio_no_recarga_la_pantalla_desde_cero() {
        // Recargar desde cero (reloadKey) borraría lo que la persona está escribiendo: nunca lo hace sola.
        val antes = ScreenRefresh.reloadKey
        ScreenRefresh.silentHandler = { }
        ScreenRefresh.runSilent()
        ScreenRefresh.noteChange()
        assertEquals(antes, ScreenRefresh.reloadKey)
    }
}
