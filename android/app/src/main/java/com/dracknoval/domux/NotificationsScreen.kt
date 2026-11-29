package com.dracknoval.domux

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavController
import com.dracknoval.domux.data.NotificationItem
import com.dracknoval.domux.ui.theme.DomuxColor

/**
 * Bandeja de notificaciones (HU-064). La pantalla solo dibuja: los datos y las acciones están en
 * [NotificationsViewModel].
 */
@Composable
fun NotificationsScreen(navController: NavController, viewModel: NotificationsViewModel = viewModel()) {
    val state by viewModel.state.collectAsState()

    DomuxScreenScaffold(title = "Notificaciones", navController = navController, showQuickActions = false) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            if (state.message.isNotBlank()) {
                DomuxMessageBanner(state.message, state.messageIsError) { viewModel.dismissMessage() }
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(
                    selected = !state.unreadOnly,
                    onClick = { viewModel.setUnreadOnly(false) },
                    label = { Text("Todas") }
                )
                FilterChip(
                    selected = state.unreadOnly,
                    onClick = { viewModel.setUnreadOnly(true) },
                    label = { Text("Nuevas (${state.unreadCount})") }
                )
            }
            when {
                state.loading && state.items.isEmpty() -> CircularProgressIndicator()
                state.visible.isEmpty() -> Text(
                    if (state.unreadOnly) "No tienes notificaciones nuevas." else "No tienes notificaciones todavía."
                )
                else -> LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(state.visible, key = { it.id }) { item ->
                        val route = notificationRoute(item.type)
                        NotificationCard(item, route) {
                            if (route != null) navController.navigate(route) { launchSingleTop = true }
                        }
                    }
                }
            }
        }
    }
}

/**
 * La pantalla a la que lleva cada tipo de notificación (los tipos los pone el servidor). Un tipo
 * sin pantalla propia («general») no se puede abrir.
 */
fun notificationRoute(type: String): String? = when (type) {
    "package" -> "registry?tab=paquetes"
    "visit" -> "registry?tab=visitas"
    "pqrs" -> "pqrs"
    "reservation" -> "reservations"
    "announcement" -> "announcements"
    "vehicle" -> "vehicles"
    "document" -> "documents"
    else -> null
}

/** El nombre corto de la pantalla a la que lleva, para el botón «Ver …» de la tarjeta. */
private fun notificationActionLabel(type: String): String? = when (type) {
    "package" -> "Ver paquetes"
    "visit" -> "Ver visitas"
    "pqrs" -> "Ver PQRS"
    "reservation" -> "Ver reservas"
    "announcement" -> "Ver comunicados"
    "vehicle" -> "Ver vehículos"
    "document" -> "Ver documentos"
    else -> null
}

@Composable
private fun NotificationCard(item: NotificationItem, route: String?, onOpen: () -> Unit) {
    DomuxCard(Modifier.fillMaxWidth().then(if (route != null) Modifier.clickable(onClick = onOpen) else Modifier)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(item.title, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                if (!item.isRead) DomuxStatusBadge("Nueva", DomuxBadgeTone.PROGRESS)
            }
            Text(item.message)
            Text(whenText(item.createdAt), style = MaterialTheme.typography.bodySmall)
            notificationActionLabel(item.type)?.let { label ->
                Text(
                    "$label ›",
                    style = MaterialTheme.typography.labelLarge,
                    color = DomuxColor.Primary,
                    modifier = Modifier.padding(top = 4.dp)
                )
            }
        }
    }
}
