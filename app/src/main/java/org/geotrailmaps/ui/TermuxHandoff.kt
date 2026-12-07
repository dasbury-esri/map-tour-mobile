package org.geotrailmaps.ui

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Environment

/**
 * PathCast demo step: runs the publisher in Termux on a trip zip saved in Downloads (docs/publish-from-the-phone.md).
 * Termux must be in the same Android user profile, have `allow-external-apps=true` in `~/.termux/termux.properties`,
 * and PathCast must hold the RUN_COMMAND permission. The publisher asks for the ArcGIS password in Termux's terminal.
 * Written from Termux's RUN_COMMAND wiki page; not yet tried on a phone.
 */
object TermuxHandoff {
    const val PERMISSION = "com.termux.permission.RUN_COMMAND"
    private const val PACKAGE = "com.termux"
    private const val HOME = "/data/data/com.termux/files/home"
    private const val BASH = "/data/data/com.termux/files/usr/bin/bash"

    /** Run by bash with the zip's path as $1 and a new folder's name as $2. Quoted, so spaces in names are safe. */
    private const val SCRIPT =
        "cd \"\$HOME/map-tour-mobile\" && python3 publisher/run.py maptour \"\$1\" --out \"\$HOME/trips/\$2\" --publish --smooth-track 30 --remove-stops --remember-hours 12; " +
            "echo; echo 'Done. Press Enter to close.'; read _"

    fun installed(context: Context): Boolean = runCatching {
        context.packageManager.getPackageInfo(PACKAGE, 0)
        true
    }.getOrDefault(false)

    fun hasPermission(context: Context): Boolean =
        context.checkSelfPermission(PERMISSION) == PackageManager.PERMISSION_GRANTED

    /** Where Android keeps this profile's Downloads: it is not always /storage/emulated/0 (other user profiles). */
    @Suppress("DEPRECATION")
    fun downloadsPath(savedAs: String): String =
        java.io.File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), savedAs).path

    /** Null if Termux was asked to run it; otherwise what went wrong, in words for the user. */
    fun publish(context: Context, savedAs: String): String? {
        if (!installed(context)) return "Termux isn't installed in this profile."
        val stem = savedAs.removeSuffix(".trip.zip").replace(Regex("[^A-Za-z0-9._-]"), "_").take(60).ifBlank { "trip" }
        val intent = Intent("com.termux.RUN_COMMAND")
            .setComponent(ComponentName(PACKAGE, "com.termux.app.RunCommandService"))
            .putExtra("com.termux.RUN_COMMAND_PATH", BASH)
            .putExtra("com.termux.RUN_COMMAND_ARGUMENTS", arrayOf("-c", SCRIPT, "pathcast", downloadsPath(savedAs), "$stem-${System.currentTimeMillis() / 1000}"))
            .putExtra("com.termux.RUN_COMMAND_WORKDIR", HOME)
            .putExtra("com.termux.RUN_COMMAND_BACKGROUND", false)
            .putExtra("com.termux.RUN_COMMAND_SESSION_ACTION", "0")
        return try {
            context.startForegroundService(intent)
            null
        } catch (e: SecurityException) {
            "Termux refused. Allow PathCast's \"Run commands in Termux\" permission, and set allow-external-apps=true in Termux (see docs/publish-from-the-phone.md)."
        } catch (e: Exception) {
            "Couldn't start Termux: ${e.message ?: e.javaClass.simpleName}"
        }
    }
}
