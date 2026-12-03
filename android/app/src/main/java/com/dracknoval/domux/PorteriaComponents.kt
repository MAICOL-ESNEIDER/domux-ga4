package com.dracknoval.domux

import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.FilterChip
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.google.zxing.BarcodeFormat
import com.journeyapps.barcodescanner.BarcodeEncoder
import com.dracknoval.domux.ui.theme.DomuxColor

// Piezas que comparten las pantallas de portería: paquetes, visitas y vehículos.

/** Estadías que el guardia puede elegir con un toque (HU-031): el texto y los minutos. */
private val STAY_OPTIONS: List<Pair<String, Int?>> = listOf(
    "Sin definir" to null,
    "30 min" to 30,
    "1 h" to 60,
    "2 h" to 120,
    "4 h" to 240,
    "8 h" to 480,
    "1 día" to 1440
)

/** Una duración en minutos escrita para leerla rápido: «45 min», «2 h 15 min» o «1 d 3 h». */
fun durationText(minutes: Int): String {
    if (minutes < 60) return "$minutes min"
    if (minutes < 24 * 60) {
        val hours = minutes / 60
        val rest = minutes % 60
        return if (rest == 0) "$hours h" else "$hours h $rest min"
    }
    val days = minutes / (24 * 60)
    val hours = (minutes % (24 * 60)) / 60
    return if (hours == 0) "$days d" else "$days d $hours h"
}

/** Lo más que se puede quedar una visita, en días (la administración puede poner menos en las reglas). */
private const val STAY_MAX_DAYS = 30

/** Los días escritos en «Otro»: de 1 a 30; null si el texto no sirve. */
fun stayDaysFrom(text: String): Int? = text.trim().toIntOrNull()?.takeIf { it in 1..STAY_MAX_DAYS }

/** Elige la estadía prevista de una visita; null es «sin definir» (HU-031). Con «Otro» se escriben de 1 a 30 días. */
@Composable
fun StayChips(selectedMinutes: Int?, onSelect: (Int?) -> Unit) {
    // «Otro» abre una cajita para los días; si la estadía que ya traía la visita no está en la lista, también.
    val isCustom = selectedMinutes != null && STAY_OPTIONS.none { it.second == selectedMinutes }
    var otherOpen by remember { mutableStateOf(isCustom) }
    var daysText by remember {
        mutableStateOf(
            if (isCustom && selectedMinutes != null && selectedMinutes % (24 * 60) == 0) {
                (selectedMinutes / (24 * 60)).toString()
            } else {
                ""
            }
        )
    }
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text("Estadía prevista (opcional)", style = MaterialTheme.typography.labelLarge)
        Row(
            modifier = Modifier.horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            STAY_OPTIONS.forEach { (label, minutes) ->
                FilterChip(
                    selected = !otherOpen && selectedMinutes == minutes,
                    onClick = {
                        otherOpen = false
                        daysText = ""
                        onSelect(minutes)
                    },
                    label = { Text(label) }
                )
            }
            FilterChip(
                selected = otherOpen,
                onClick = {
                    otherOpen = true
                    onSelect(stayDaysFrom(daysText)?.let { it * 24 * 60 })
                },
                label = { Text("Otro") }
            )
        }
        if (otherOpen) {
            val days = stayDaysFrom(daysText)
            OutlinedTextField(
                value = daysText,
                onValueChange = { typed ->
                    val clean = typed.filter { it.isDigit() }.take(2)
                    daysText = clean
                    onSelect(stayDaysFrom(clean)?.let { it * 24 * 60 })
                },
                label = { Text("¿Cuántos días? (de 1 a $STAY_MAX_DAYS)") },
                isError = daysText.isNotEmpty() && days == null,
                supportingText = {
                    if (daysText.isNotEmpty() && days == null) Text("Escribe un número de 1 a $STAY_MAX_DAYS")
                },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                modifier = Modifier.fillMaxWidth()
            )
        }
    }
}

/** La imagen de un QR lista para mostrar y compartir; null si no se pudo generar. */
@Composable
fun rememberQrBitmap(data: String?): Bitmap? = remember(data) {
    if (data.isNullOrBlank()) {
        null
    } else {
        try {
            BarcodeEncoder().encodeBitmap(data, BarcodeFormat.QR_CODE, 640, 640)
        } catch (exception: Exception) {
            null
        }
    }
}

/** Muestra el QR sobre fondo blanco (así lo lee cualquier cámara); [modifier] puede alinearlo. */
@Composable
fun QrImage(bitmap: Bitmap?, description: String, modifier: Modifier = Modifier, size: Dp = 220.dp) {
    if (bitmap == null) {
        Text(
            "No se pudo generar la imagen del QR.",
            color = DomuxColor.Bad,
            style = MaterialTheme.typography.bodySmall
        )
        return
    }
    Image(
        bitmap = bitmap.asImageBitmap(),
        contentDescription = description,
        modifier = modifier.size(size)
    )
}
