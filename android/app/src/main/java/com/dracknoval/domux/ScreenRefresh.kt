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

/** El botón de la barra de arriba. */
@Composable
fun DomuxRefreshAction() {
    IconButton(onClick = { ScreenRefresh.run() }) {
        Icon(painterResource(R.drawable.ic_refresh), contentDescription = "Recargar esta pantalla")
    }
}
