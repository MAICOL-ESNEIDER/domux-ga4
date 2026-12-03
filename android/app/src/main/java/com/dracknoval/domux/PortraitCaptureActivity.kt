package com.dracknoval.domux

import com.journeyapps.barcodescanner.CaptureActivity
import com.journeyapps.barcodescanner.ScanOptions

/**
 * La pantalla de la cámara para escanear, con el celular parado (vertical) y el marco en el centro.
 * La que trae la librería solo funciona con el celular acostado; esta solo cambia eso (ver el manifiesto).
 */
class PortraitCaptureActivity : CaptureActivity()

/** Las opciones para escanear un QR: celular vertical, marco al centro y un texto que dice qué escanear. */
fun domuxScanOptions(prompt: String): ScanOptions =
    ScanOptions()
        .setDesiredBarcodeFormats(ScanOptions.QR_CODE)
        .setCaptureActivity(PortraitCaptureActivity::class.java)
        .setOrientationLocked(false)
        .setBeepEnabled(false)
        .setPrompt(prompt)
