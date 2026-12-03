package com.dracknoval.domux

import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.res.painterResource

/**
 * El ícono de recargar de la barra de arriba: está en todas las pantallas y recarga la pantalla
 * (o la pestaña) que la persona tiene abierta en ese momento.
 *
 * Cada pantalla, o cada pestaña, dice qué hace al recargar con [OnScreenRefresh]. Solo vale la que
 * está a la vista: al cambiar de pestaña o de pantalla, la anterior se da de baja sola. Si una
 * pantalla no dijo nada, el ícono la vuelve a dibujar desde cero ([reloadKey]).
 */
object ScreenRefresh {
    var handler by mutableStateOf<(() -> Unit)?>(null)
    var reloadKey by mutableIntStateOf(0)

    /**
     * Lo que la pantalla a la vista hace para ponerse al día EN SILENCIO (sin barra de carga, sin avisos de
     * error si no hay internet, sin tocar formularios). Solo las listas y los números lo declaran.
     */
    var silentHandler by mutableStateOf<(() -> Unit)?>(null)

    /** Cuántas acciones han salido bien desde que se abrió la app: cada una avisa que «algo cambió». */
    var changeTick by mutableIntStateOf(0)

    /** Cuándo se hizo la última actualización en silencio (para no repetirla de más). */
    private var lastSilentAt = 0L

    /** Una acción (guardar, entregar, escanear...) acaba de salir bien: la pantalla a la vista se actualiza. */
    fun noteChange() {
        changeTick++
    }

    /** Actualiza en silencio la pantalla a la vista, si tiene cómo. Con [minGapMs] evita repetir sin necesidad. */
    fun runSilent(minGapMs: Long = 0L) {
        val now = System.currentTimeMillis()
        if (now - lastSilentAt < minGapMs) return
        val current = silentHandler ?: return
        lastSilentAt = now
        current()
    }

    /** Lo que pasa al tocar el ícono. */
    fun run() {
        val current = handler
        if (current != null) current() else reloadKey++
    }
}

/** Anota qué hace el ícono de recargar mientras esta pantalla (o pestaña) esté a la vista. */
@Composable
fun OnScreenRefresh(action: () -> Unit) {
    val latest by rememberUpdatedState(action)
    DisposableEffect(Unit) {
        val mine: () -> Unit = { latest() }
        ScreenRefresh.handler = mine
        onDispose { if (ScreenRefresh.handler === mine) ScreenRefresh.handler = null }
    }
}

/**
 * Dice cómo se pone al día en silencio esta lista mientras esté a la vista: cada vez que algo cambia,
 * cada 45 segundos y al abrirla. No debe mostrar barras de carga ni errores, ni tocar lo que la persona
 * está escribiendo. Solo vale la que está a la vista.
 */
@Composable
fun OnScreenAutoRefresh(action: () -> Unit) {
    val latest by rememberUpdatedState(action)
    DisposableEffect(Unit) {
        val mine: () -> Unit = { latest() }
        ScreenRefresh.silentHandler = mine
        // Al aparecer (por ejemplo, al cambiar de pestaña) se pone al día, pero no si acaba de hacerse.
        ScreenRefresh.runSilent(minGapMs = 3_000L)
        onDispose { if (ScreenRefresh.silentHandler === mine) ScreenRefresh.silentHandler = null }
    }
}

/** El botón de la barra de arriba. */
@Composable
fun DomuxRefreshAction() {
    IconButton(onClick = { ScreenRefresh.run() }) {
        Icon(painterResource(R.drawable.ic_refresh), contentDescription = "Recargar esta pantalla")
    }
}
