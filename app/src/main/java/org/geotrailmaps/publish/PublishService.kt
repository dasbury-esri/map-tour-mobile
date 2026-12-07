package org.geotrailmaps.publish

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import android.os.PowerManager
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import org.geotrailmaps.App
import org.geotrailmaps.MainActivity
import org.geotrailmaps.R

/**
 * PathCast: keeps the app running while [InAppPublish] publishes, so the user can switch apps or lock the phone.
 * A foreground service with a progress notification and a wake lock; when the publish ends it leaves a notification
 * that opens the app, where the result is shown. The work itself stays in [InAppPublish].
 */
class PublishService : Service() {
    private val scope = MainScope()
    private val notifications by lazy { getSystemService(NotificationManager::class.java) }
    private var wakeLock: PowerManager.WakeLock? = null
    private var watcher: Job? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        notifications.createNotificationChannel(NotificationChannel(PROGRESS_CHANNEL, "Publishing", NotificationManager.IMPORTANCE_LOW))
        notifications.createNotificationChannel(NotificationChannel(RESULT_CHANNEL, "Publish finished", NotificationManager.IMPORTANCE_DEFAULT))
        if (intent?.action == ACTION_CANCEL) {
            (application as App).inAppPublish.cancel()
            if (watcher == null) stopSelf()
            return START_NOT_STICKY
        }
        startForeground(PROGRESS_ID, progress("Starting…"), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        if (wakeLock == null) {
            wakeLock = getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "pathcast:publish").apply {
                setReferenceCounted(false)
                acquire(WAKE_LIMIT_MS)
            }
        }
        watcher?.cancel()
        watcher = scope.launch {
            (application as App).inAppPublish.state.collect { state ->
                when (state) {
                    is InAppPublish.State.Running ->
                        notifications.notify(PROGRESS_ID, progress(state.log.lines().lastOrNull { it.isNotBlank() }?.trim() ?: "Starting…"))
                    is InAppPublish.State.Done ->
                        finish(if (state.items.any { it.type == "StoryMap" }) "Draft story created" else "Web map created", "Tap to open PathCast.")
                    is InAppPublish.State.Failed -> finish(if (state.cancelled) "Publish cancelled" else "Couldn't publish", state.message)
                    InAppPublish.State.Idle -> finish(null, null)
                }
            }
        }
        return START_NOT_STICKY
    }

    /** Android 15 limits how long a data-sync service may run in a day; stop cleanly if that is reached. */
    override fun onTimeout(startId: Int, fgsType: Int) {
        stopSelf()
    }

    override fun onDestroy() {
        scope.cancel()
        wakeLock?.takeIf { it.isHeld }?.release()
        wakeLock = null
        super.onDestroy()
    }

    private fun finish(title: String?, text: String?) {
        stopForeground(STOP_FOREGROUND_REMOVE)
        if (title != null) notifications.notify(RESULT_ID, builder(RESULT_CHANNEL, title, text.orEmpty()).setAutoCancel(true).build())
        stopSelf()
    }

    private fun progress(line: String): Notification =
        builder(PROGRESS_CHANNEL, "Publishing to ArcGIS", line)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
            .addAction(
                Notification.Action.Builder(
                    null, "Cancel",
                    PendingIntent.getService(this, 0, Intent(this, PublishService::class.java).setAction(ACTION_CANCEL), PendingIntent.FLAG_IMMUTABLE),
                ).build(),
            )
            .build()

    private fun builder(channel: String, title: String, text: String): Notification.Builder {
        val open = PendingIntent.getActivity(
            this, 0,
            Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE,
        )
        return Notification.Builder(this, channel)
            .setSmallIcon(R.drawable.ic_notification_track)
            .setContentTitle(title)
            .setContentText(text)
            .setContentIntent(open)
    }

    companion object {
        private const val ACTION_CANCEL = "org.geotrailmaps.publish.CANCEL"
        private const val PROGRESS_CHANNEL = "publish_progress"
        private const val RESULT_CHANNEL = "publish_result"
        private const val PROGRESS_ID = 7101
        const val RESULT_ID = 7102
        private const val WAKE_LIMIT_MS = 30 * 60_000L
    }
}
