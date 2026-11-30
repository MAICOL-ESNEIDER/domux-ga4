import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("io.github.takahirom.roborazzi")
    id("com.google.gms.google-services") version "4.4.2" apply false
}

if (file("google-services.json").isFile) {
    apply(plugin = "com.google.gms.google-services")
    // La versión de pruebas tiene otro identificador (ver buildTypes) que Firebase no conoce:
    // se arma sin avisos al celular, igual que cuando no hay google-services.json.
    tasks.configureEach {
        if (name.startsWith("process") && name.endsWith("DebugGoogleServices")) enabled = false
    }
}

val localProperties = Properties().apply {
    rootProject.file("local.properties").takeIf { it.isFile }?.inputStream()?.use { load(it) }
}
val devBaseUrl = localProperties.getProperty("domux.dev.baseUrl")
    ?.trim()
    ?.takeIf { it.isNotEmpty() }
    ?: "http://10.0.2.2:5000/"
val escapedDevBaseUrl = devBaseUrl
    .replace("\\", "\\\\")
    .replace("\"", "\\\"")

android {
    namespace = "com.dracknoval.domux"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.dracknoval.domux"
        minSdk = 24
        targetSdk = 34
        // El número de versión sube solo con cada armado en GitHub: así cada APK nueva se puede
        // instalar encima de la anterior sin borrar nada. En el computador de uno vale 1.
        versionCode = System.getenv("GITHUB_RUN_NUMBER")?.toIntOrNull() ?: 1
        versionName = "1.0"

        // URL base del backend. Cambia aquí o sobreescribe en distintos builds si lo necesitas.
        // Por defecto apunta al servicio desplegado en Render; para desarrollo local usa 10.0.2.2:5000.
        buildConfigField("String", "BASE_URL", "\"https://domux-ga4.onrender.com/\"")

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        vectorDrawables {
            useSupportLibrary = true
        }
    }

    // Firma de la APK. La llave y sus claves NO están en el repositorio: GitHub las entrega como
    // secretos al armar la app (ver .github/workflows/ci.yml). Sin ellas no hay APK firmada.
    val llaveDeFirma = System.getenv("DOMUX_LLAVE_ARCHIVO")?.takeIf { it.isNotBlank() }
    signingConfigs {
        if (llaveDeFirma != null) {
            create("domux") {
                storeFile = file(llaveDeFirma)
                storePassword = System.getenv("DOMUX_LLAVE_CLAVE")
                keyAlias = System.getenv("DOMUX_LLAVE_ALIAS")
                keyPassword = System.getenv("DOMUX_LLAVE_CLAVE")
            }
        }
    }

    buildTypes {
        // La versión de pruebas (Android Studio o el armado de GitHub) se instala como otra app,
        // «DOMUX pruebas». Así nunca choca con la app firmada que se descarga del QR: Android no deja
        // instalar una app encima de otra con el mismo identificador y distinta firma.
        debug {
            applicationIdSuffix = ".pruebas"
            versionNameSuffix = "-pruebas"
        }
        release {
            if (llaveDeFirma != null) signingConfig = signingConfigs.getByName("domux")
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    // Definir flavors para poder cambiar la BASE_URL sin editar código.
    flavorDimensions += "environment"
    productFlavors {
        create("dev") {
            dimension = "environment"
            // Para un teléfono físico, define domux.dev.baseUrl=http://<IP-LAN>:5000/ en local.properties.
            buildConfigField("String", "BASE_URL", "\"$escapedDevBaseUrl\"")
        }
        create("prod") {
            dimension = "environment"
            // URL por defecto apuntando al servicio desplegado en Render
            buildConfigField("String", "BASE_URL", "\"https://domux-ga4.onrender.com/\"")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
        // Habilitar generación de BuildConfig para poder usar buildConfigField por flavor
        buildConfig = true
    }
    composeOptions {
        kotlinCompilerExtensionVersion = "1.5.14"
    }
    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
    // Pruebas de la app en el computador (sin celular): dibujan las pantallas con datos de mentira y
    // sacan una foto de cada una. Corren solo en GitHub; ver app/src/test.
    testOptions {
        unitTests {
            isIncludeAndroidResources = true
        }
    }
}

// Dibujar pantallas en el computador pide más memoria y el dibujo «hardware» de Robolectric.
tasks.withType<Test>().configureEach {
    maxHeapSize = "2g"
    systemProperty("robolectric.pixelCopyRenderMode", "hardware")
    // Si una prueba de pantalla falla, que el registro de GitHub diga por qué.
    testLogging {
        events("failed")
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
        showCauses = true
        showStackTraces = true
    }
}

dependencies {
    implementation(platform("com.google.firebase:firebase-bom:33.4.0"))
    implementation("com.google.firebase:firebase-messaging")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.8.1")
    implementation(platform("androidx.compose:compose-bom:2024.09.00"))
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.6")
    // ViewModel: guarda el estado de las pantallas nuevas fuera del dibujo (MVVM).
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.6")
    implementation("androidx.activity:activity-compose:1.9.2")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3:1.3.0")
    implementation("com.google.android.material:material:1.12.0")
    // Navigation Compose: nos deja movernos entre pantallas con rutas ("login", "home", etc.)
    implementation("androidx.navigation:navigation-compose:2.8.1")
    // Retrofit + Gson: consumo de la API REST del backend Flask.
    implementation("com.squareup.retrofit2:retrofit:2.11.0")
    implementation("com.squareup.retrofit2:converter-gson:2.11.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    implementation("com.google.zxing:core:3.5.3")
    // Corrutinas: para las funciones "suspend" de las llamadas de red.
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    debugImplementation("androidx.compose.ui:ui-tooling")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
    // Fotos de pantalla: Robolectric simula el celular en el computador y Roborazzi guarda la foto.
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.13")
    testImplementation("androidx.compose.ui:ui-test-junit4")
    testImplementation("io.github.takahirom.roborazzi:roborazzi:1.26.0")
    testImplementation("io.github.takahirom.roborazzi:roborazzi-compose:1.26.0")
}
