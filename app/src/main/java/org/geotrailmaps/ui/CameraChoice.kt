package org.geotrailmaps.ui

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.result.contract.ActivityResultContracts
import org.geotrailmaps.data.PhotoStore

// PathCast: since Android 11 a "take a photo" request reaches only the phone's built-in camera, unless the app
// names another one. Open Camera can record the compass direction in the photo, so it can be named here.

private const val OPEN_CAMERA = "net.sourceforge.opencamera"

fun hasOpenCamera(context: Context): Boolean = runCatching { context.packageManager.getPackageInfo(OPEN_CAMERA, 0) }.isSuccess

/** Takes a photo with Open Camera when that is chosen in Settings and installed, else with the phone's camera. */
class TakePictureWithChosenCamera : ActivityResultContracts.TakePicture() {
    override fun createIntent(context: Context, input: Uri): Intent {
        val intent = super.createIntent(context, input)
        if (PhotoStore.usesOpenCamera(context) && hasOpenCamera(context)) intent.setPackage(OPEN_CAMERA)
        return intent
    }
}
