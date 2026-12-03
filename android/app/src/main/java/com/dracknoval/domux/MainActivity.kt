package com.dracknoval.domux

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import com.dracknoval.domux.ui.theme.DomuxColor
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.res.painterResource
import androidx.compose.material3.TextButton
import androidx.compose.material3.Icon
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.Spacer
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.dracknoval.domux.data.AppPreferences
import com.dracknoval.domux.data.AppTempFiles
import com.dracknoval.domux.data.PushRegistration
import com.dracknoval.domux.data.RetrofitClient
import com.dracknoval.domux.data.Session
import com.dracknoval.domux.ui.theme.DomuxAppTheme
import kotlinx.coroutines.launch

// Los atajos del buscador y de «+ Nuevo» abren una pantalla ya en una pestaña («tab») o con un texto
// de búsqueda puesto («search»). Sin ellos, cada pantalla abre como siempre.
private val tabArg = navArgument("tab") {
    type = NavType.StringType
    defaultValue = ""
}
private val searchArg = navArgument("search") {
    type = NavType.StringType
    defaultValue = ""
}
// El tipo de persona con el que abre el registro de una visita («visitante», «domiciliario» o «contratista»).
private val typeArg = navArgument("type") {
    type = NavType.StringType
    defaultValue = ""
}
// Un filtro ya puesto al abrir una lista (por ejemplo «abierta» en PQRS); las tarjetas del inicio del administrador lo usan.
private val filterArg = navArgument("filter") {
    type = NavType.StringType
    defaultValue = ""
}

class MainActivity : ComponentActivity() {
    private lateinit var appNavController: NavHostController
    private var pendingNotificationRoute: String? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Al abrir la app se borra lo temporal que haya quedado de la vez anterior (adjuntos abiertos, QR compartido).
        if (savedInstanceState == null) AppTempFiles.clearAll(this)
        Session.restore(this)
        // El tamaño del texto que la persona eligió en Preferencias.
        AppPreferences.load(this)
        // Otra app puede abrir esta pantalla con datos propios: se deja solo lo del aviso, antes de que la
        // navegación lea el Intent.
        setIntent(intent.withoutForeignData())
        pendingNotificationRoute = intent.notificationRoute()
        markNotificationOpened(intent)
        DomuxLocalNotifications.createChannel(this)
        setContent {
            DomuxAppTheme {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = MaterialTheme.colorScheme.background
                ) {
                    val navController = rememberNavController()
                    appNavController = navController
                    NavHost(navController = navController, startDestination = "session") {
                        composable("session") {
                            SessionStartupScreen(navController, ::navigateAfterAuthentication)
                        }
                        composable("login") {
                            LoginScreen(navController, ::navigateAfterAuthentication)
                        }
                        composable("home") { HomeScreen(navController) }
                        composable("activity") { GuardActivityScreen(navController) }
                        composable("announcements?tab={tab}", arguments = listOf(tabArg)) { entry ->
                            AnnouncementsScreen(navController, initialTab = entry.arguments?.getString("tab").orEmpty())
                        }
                        composable(
                            "pqrs?residentId={residentId}&tab={tab}&search={search}&filter={filter}",
                            arguments = listOf(
                                navArgument("residentId") {
                                    type = NavType.IntType
                                    defaultValue = -1
                                },
                                tabArg,
                                searchArg,
                                filterArg
                            )
                        ) { entry ->
                            PqrsScreen(
                                navController,
                                entry.arguments?.getInt("residentId")?.takeIf { it > 0 },
                                initialTab = entry.arguments?.getString("tab").orEmpty(),
                                initialSearch = entry.arguments?.getString("search").orEmpty(),
                                initialFilter = entry.arguments?.getString("filter").orEmpty()
                            )
                        }
                        composable(
                            "reservations?residentId={residentId}&tab={tab}&filter={filter}",
                            arguments = listOf(
                                navArgument("residentId") {
                                    type = NavType.IntType
                                    defaultValue = -1
                                },
                                tabArg,
                                filterArg
                            )
                        ) { entry ->
                            ReservationsScreen(
                                navController,
                                entry.arguments?.getInt("residentId")?.takeIf { it > 0 },
                                initialTab = entry.arguments?.getString("tab").orEmpty(),
                                initialFilter = entry.arguments?.getString("filter").orEmpty()
                            )
                        }
                        // «tab» abre portería en una pestaña: «paquetes» o «visitas» (los botones del guardia).
                        composable("registry?tab={tab}&search={search}&filter={filter}&type={type}", arguments = listOf(tabArg, searchArg, filterArg, typeArg)) { entry ->
                            RegistryScreen(
                                navController,
                                initialTab = entry.arguments?.getString("tab").orEmpty(),
                                initialSearch = entry.arguments?.getString("search").orEmpty(),
                                initialFilter = entry.arguments?.getString("filter").orEmpty(),
                                initialType = entry.arguments?.getString("type").orEmpty()
                            )
                        }
                        // «Llegó alguien»: el primer paso para registrar una visita o un paquete en la portería.
                        composable("arrival") { ArrivalScreen(navController) }
                        composable("vehicles?tab={tab}&search={search}", arguments = listOf(tabArg, searchArg)) { entry ->
                            VehiclesScreen(
                                navController,
                                initialTab = entry.arguments?.getString("tab").orEmpty(),
                                initialSearch = entry.arguments?.getString("search").orEmpty()
                            )
                        }
                        composable("createUser?tab={tab}&search={search}", arguments = listOf(tabArg, searchArg)) { entry ->
                            CreateUserScreen(
                                navController,
                                initialTab = entry.arguments?.getString("tab").orEmpty(),
                                initialSearch = entry.arguments?.getString("search").orEmpty()
                            )
                        }
                        composable(
                            "structure?action={action}",
                            arguments = listOf(navArgument("action") {
                                type = NavType.StringType
                                defaultValue = ""
                            })
                        ) { entry ->
                            StructureScreen(navController, initialAction = entry.arguments?.getString("action").orEmpty())
                        }
                        composable("profile") { ResidentProfileScreen(navController) }
                        composable(
                            "unitProfile/{apartment}",
                            arguments = listOf(navArgument("apartment") { type = NavType.StringType })
                        ) { entry ->
                            UnitProfileScreen(
                                navController,
                                entry.arguments?.getString("apartment").orEmpty()
                            )
                        }
                        composable("notifications") { NotificationsScreen(navController) }
                        composable("documents") { DocumentsScreen(navController) }
                        composable("reports") { ReportsScreen(navController) }
                        composable("assist") { AssistScreen(navController) }
                        composable("unitRules") { UnitRulesScreen(navController) }
                        composable("unitAndZones") { UnitAndZonesScreen(navController) }
                        // Documentos legales (públicos): sin «slug» es la lista; con «slug», el texto de ese documento.
                        composable(
                            "legal?slug={slug}",
                            arguments = listOf(navArgument("slug") {
                                type = NavType.StringType
                                defaultValue = ""
                            })
                        ) { entry ->
                            LegalScreen(navController, slug = entry.arguments?.getString("slug").orEmpty())
                        }
                        composable("more") { MoreScreen(navController) }
                        composable("search") { SearchScreen(navController) }
                        composable("preferences") { PreferencesScreen(navController) }
                    }
                    // Con una contraseña temporal (se la restableció el administrador) esta pantalla
                    // tapa todo lo demás hasta que la persona ponga una propia.
                    if (Session.mustChangePassword) {
                        PasswordChangeScreen(
                            onChanged = { navController.navigate("home") { popUpTo(0) } },
                            onLoggedOut = { navController.navigate("login") { popUpTo(0) } }
                        )
                    } else if (Session.legalAcceptanceRequired) {
                        // Pantalla «Acepto»: la primera vez que entra (y cuando cambian los textos legales)
                        // la persona lee y acepta cómo se usan sus datos. Va después de la contraseña.
                        LegalAcceptScreen(
                            onAccepted = { navController.navigate("home") { popUpTo(0) } },
                            onLoggedOut = { navController.navigate("login") { popUpTo(0) } }
                        )
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        val clean = intent.withoutForeignData()
        super.onNewIntent(clean)
        setIntent(clean)
        markNotificationOpened(clean)
        pendingNotificationRoute = clean.notificationRoute() ?: return
        if (
            ::appNavController.isInitialized &&
            appNavController.currentDestination?.route !in setOf("session", "login")
        ) {
            navigateAfterAuthentication()
        }
    }

    private fun navigateAfterAuthentication() {
        val route = pendingNotificationRoute
        pendingNotificationRoute = null
        if (route != null) appNavController.navigate(route)
    }

    private fun markNotificationOpened(intent: Intent) {
        val notificationId = intent.getStringExtra("notificationId")?.toIntOrNull()
            ?: intent.getIntExtra("notification_id", -1).takeIf { it > 0 }
        if (notificationId != null) DomuxLocalNotifications.markSeen(this, notificationId)
    }

    /**
     * Una copia del Intent sin enlace (data) ni extras ajenos: solo conserva la ruta y el número del aviso.
     * Así otra app no puede poner delante una pantalla interna por el enlace de la librería de navegación.
     */
    private fun Intent.withoutForeignData(): Intent {
        val route = getStringExtra(EXTRA_NOTIFICATION_ROUTE)
        val legacyRoute = getStringExtra("route")
        val idText = getStringExtra("notificationId")
        val idNumber = getIntExtra("notification_id", -1)
        return Intent(this).apply {
            data = null
            clipData = null
            replaceExtras(null as Bundle?)
            if (route != null) putExtra(EXTRA_NOTIFICATION_ROUTE, route)
            if (legacyRoute != null) putExtra("route", legacyRoute)
            if (idText != null) putExtra("notificationId", idText)
            if (idNumber > 0) putExtra("notification_id", idNumber)
        }
    }

    private fun Intent.notificationRoute(): String? {
        val route = getStringExtra(EXTRA_NOTIFICATION_ROUTE) ?: getStringExtra("route")
        return route?.takeIf {
            it in setOf("pqrs", "reservations", "registry", "vehicles", "announcements", "notifications")
        }
    }

    companion object {
        const val EXTRA_NOTIFICATION_ROUTE = "domux_notification_route"
    }
}

/** Por qué no se pudo abrir la sesión: sirve para decirlo con palabras simples y sin texto técnico. */
private enum class StartupProblem(val title: String, val help: String) {
    NO_INTERNET(
        "Sin conexión a internet",
        "Revisa que tu celular tenga datos o wifi y vuelve a intentar. Tu sesión sigue guardada."
    ),
    SERVER_WAKING(
        "El servidor está despertando",
        "Esto pasa cuando nadie lo usó hace un rato. Puede tardar hasta 1 minuto: espera y toca Reintentar."
    ),
    OTHER(
        "No pudimos abrir tu sesión",
        "Algo salió mal de nuestro lado. Toca Reintentar; si sigue igual, vuelve a iniciar sesión."
    )
}

@Composable
private fun SessionStartupScreen(
    navController: NavHostController,
    onAuthenticated: () -> Unit
) {
    var problem by remember { mutableStateOf<StartupProblem?>(null) }
    var validating by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current

    fun validateSession() {
        scope.launch {
            if (Session.token.isNullOrBlank()) {
                navController.navigate("login") { popUpTo("session") { inclusive = true } }
                return@launch
            }
            validating = true
            problem = null
            try {
                val response = RetrofitClient.api.currentSession(Session.bearer())
                if (response.isSuccessful) {
                    val user = response.body()?.user
                    if (user == null) {
                        problem = StartupProblem.OTHER
                    } else {
                        Session.updateFrom(user)
                        Session.persist(context)
                        PushRegistration.registerAfterAuthentication(context.applicationContext)
                        navController.navigate("home") { popUpTo("session") { inclusive = true } }
                        onAuthenticated()
                    }
                } else if (response.code() == 401) {
                    Session.clear(context)
                    navController.navigate("login") { popUpTo("session") { inclusive = true } }
                } else if (response.code() in 500..599) {
                    problem = StartupProblem.SERVER_WAKING
                } else {
                    problem = StartupProblem.OTHER
                }
            } catch (exception: Exception) {
                // Sin texto técnico en pantalla: solo se distingue «no hay internet» de «el servidor tarda».
                problem = when (exception) {
                    is java.net.UnknownHostException, is java.net.ConnectException -> StartupProblem.NO_INTERNET
                    is java.net.SocketTimeoutException -> StartupProblem.SERVER_WAKING
                    else -> StartupProblem.OTHER
                }
            } finally {
                validating = false
            }
        }
    }

    LaunchedEffect(Unit) { validateSession() }
    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        val current = problem
        if (validating || current == null) {
            CircularProgressIndicator()
            Spacer(Modifier.height(16.dp))
            Text(
                "Conectando con el servidor…",
                style = MaterialTheme.typography.bodyMedium,
                color = DomuxColor.TextMuted,
                textAlign = TextAlign.Center
            )
        } else {
            Icon(
                painterResource(R.drawable.ic_warning),
                contentDescription = null,
                tint = DomuxColor.Warn,
                modifier = Modifier.size(56.dp)
            )
            Spacer(Modifier.height(16.dp))
            Text(
                current.title,
                style = MaterialTheme.typography.titleLarge,
                color = DomuxColor.TextBright,
                textAlign = TextAlign.Center,
                modifier = Modifier.semantics { heading() }
            )
            Spacer(Modifier.height(8.dp))
            Text(
                current.help,
                style = MaterialTheme.typography.bodyMedium,
                color = DomuxColor.TextMuted,
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(24.dp))
            Button(
                onClick = ::validateSession,
                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
            ) { Text("Reintentar") }
            Spacer(Modifier.height(8.dp))
            TextButton(
                onClick = {
                    Session.clear(context)
                    navController.navigate("login") { popUpTo("session") { inclusive = true } }
                },
                modifier = Modifier.heightIn(min = 48.dp)
            ) { Text("Iniciar sesión de nuevo") }
        }
    }
}
