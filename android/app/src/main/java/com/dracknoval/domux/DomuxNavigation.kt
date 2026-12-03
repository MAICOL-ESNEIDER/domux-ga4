package com.dracknoval.domux

import androidx.navigation.NavBackStackEntry
import androidx.navigation.NavController
import com.dracknoval.domux.data.Session

/**
 * El menú de cada rol. En el celular va abajo (barra de 5 botones) y en la tablet a la izquierda
 * (riel). Lo que no cabe va en «Más» (en el residente, «Mi hogar»). Los nombres son los mismos de
 * la web y de Jira: «Comunicados», «Usuarios», «Archivados».
 */
data class DomuxDestination(val label: String, val route: String, val icon: Int) {
    /** La ruta sin lo que va después del «?», como la registra la navegación. */
    val base: String get() = route.substringBefore("?")

    /** La pestaña que abre en portería («visitas» o «paquetes»), si la ruta la dice. */
    val tab: String? get() = route.substringAfter("tab=", "").takeIf { it.isNotEmpty() }

    /** true si [entry] es esta misma pantalla (y la misma pestaña de portería, si la tiene). */
    fun matches(entry: NavBackStackEntry?): Boolean {
        val current = entry?.destination?.route?.substringBefore("?") ?: return false
        if (current != base) return false
        val wanted = tab ?: return true
        val open = entry.arguments?.getString("tab").orEmpty().ifEmpty { "paquetes" }
        return open == wanted
    }
}

private val Home = DomuxDestination("Inicio", "home", R.drawable.ic_home)
private val Announcements = DomuxDestination("Comunicados", "announcements", R.drawable.ic_campaign)
private val Reservations = DomuxDestination("Reservas", "reservations", R.drawable.ic_event)
private val Pqrs = DomuxDestination("PQRS", "pqrs", R.drawable.ic_forum)
private val Vehicles = DomuxDestination("Vehículos", "vehicles", R.drawable.ic_car)
private val Notifications = DomuxDestination("Notificaciones", "notifications", R.drawable.ic_notifications)
private val Preferences = DomuxDestination("Preferencias", "preferences", R.drawable.ic_settings)
private val Legal = DomuxDestination("Legal y privacidad", "legal", R.drawable.ic_description)
private val Documents = DomuxDestination("Documentos", "documents", R.drawable.ic_folder)
private val Reports = DomuxDestination("Informes", "reports", R.drawable.ic_description)
private val Assist = DomuxDestination("Ayudar a un residente", "assist", R.drawable.ic_group)

/** Los botones principales del rol que tiene la sesión. */
fun mainDestinations(): List<DomuxDestination> = when {
    Session.isAdmin -> listOf(
        Home,
        Pqrs,
        Reservations,
        DomuxDestination("Portería", "registry", R.drawable.ic_shield),
        DomuxDestination("Más", "more", R.drawable.ic_more)
    )
    Session.isGuard -> listOf(
        DomuxDestination("Portería", "home", R.drawable.ic_shield),
        DomuxDestination("Visitas", "registry?tab=visitas", R.drawable.ic_person),
        DomuxDestination("Paquetes", "registry?tab=paquetes", R.drawable.ic_package),
        Vehicles,
        DomuxDestination("Más", "more", R.drawable.ic_more)
    )
    else -> listOf(
        Home,
        Announcements,
        Reservations,
        Pqrs,
        DomuxDestination("Mi hogar", "more", R.drawable.ic_my_home)
    )
}

/** Lo que aparece en «Más» (o en «Mi hogar») para el rol que tiene la sesión. */
fun moreDestinations(): List<DomuxDestination> = when {
    Session.isAdmin -> listOf(
        Announcements,
        Assist,
        Reports,
        Vehicles,
        DomuxDestination("Usuarios", "createUser", R.drawable.ic_group),
        Documents,
        DomuxDestination("Estructura de la unidad", "structure", R.drawable.ic_building),
        DomuxDestination("Reglas de la unidad", "unitRules", R.drawable.ic_settings),
        DomuxDestination("Datos de la unidad y zonas", "unitAndZones", R.drawable.ic_info),
        Notifications,
        Preferences,
        Legal
    )
    Session.isGuard -> listOf(
        DomuxDestination("Entradas y entregas de hoy", "activity", R.drawable.ic_schedule),
        Announcements, Documents, Notifications, Preferences, Legal
    )
    else -> listOf(
        DomuxDestination("Mi perfil", "profile", R.drawable.ic_person),
        DomuxDestination("Mis paquetes", "registry?tab=paquetes", R.drawable.ic_package),
        DomuxDestination("Mis visitas y mi QR", "registry?tab=visitas", R.drawable.ic_qr_scan),
        Documents,
        Notifications,
        Preferences,
        Legal
    )
}

/**
 * «Más» con títulos: lo mismo que [moreDestinations], partido en bloques para que la lista larga
 * se lea de un vistazo (lo que se hace a diario, la unidad y la cuenta de la persona).
 */
fun moreGroups(): List<Pair<String, List<DomuxDestination>>> {
    val all = moreDestinations()
    val account = setOf(Notifications.label, Preferences.label, Legal.label)
    val unit = setOf("Estructura de la unidad", "Reglas de la unidad", "Datos de la unidad y zonas")
    val own = all.filter { it.label !in account && it.label !in unit }
    val ownTitle = when {
        Session.isAdmin -> "Gestión del conjunto"
        Session.isGuard -> "Mi turno y consultas"
        else -> "Mi hogar"
    }
    return listOf(
        ownTitle to own,
        "La unidad" to all.filter { it.label in unit },
        "Mi cuenta" to all.filter { it.label in account }
    ).filter { it.second.isNotEmpty() }
}

/**
 * Abre un botón del menú principal. El inicio queda siempre debajo: «atrás» desde cualquier
 * botón vuelve al inicio y no se apilan pantallas repetidas. Cada vez que se abre, la pantalla
 * pide sus datos de nuevo (nada se queda viejo).
 */
fun NavController.openMainDestination(route: String) {
    navigate(route) {
        popUpTo("home")
        launchSingleTop = true
    }
}
