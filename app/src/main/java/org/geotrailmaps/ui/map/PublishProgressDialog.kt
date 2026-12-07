package org.geotrailmaps.ui.map

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import org.geotrailmaps.publish.InAppPublish

/** PathCast (spike/chaquopy): progress and result of publishing from inside the app. Shows nothing when idle. */
@Composable
fun PublishProgressDialog(publish: InAppPublish) {
    val state by publish.state.collectAsState()
    val context = LocalContext.current
    val view = LocalView.current
    val running = state is InAppPublish.State.Running
    // The phone's screen stays on while it publishes: a locked phone may stop the app.
    DisposableEffect(running) {
        view.keepScreenOn = running
        onDispose { view.keepScreenOn = false }
    }
    when (val s = state) {
        InAppPublish.State.Idle -> Unit
        is InAppPublish.State.Running -> AlertDialog(
            onDismissRequest = {},
            title = { Text("Publishing to ArcGIS") },
            text = {
                Column {
                    Text("Keep PathCast open until this finishes. Photos and the map picture can take a few minutes.")
                    LinearProgressIndicator(Modifier.padding(top = 12.dp))
                    Text(s.log.lines().takeLast(8).joinToString("\n"), Modifier.padding(top = 12.dp), style = MaterialTheme.typography.bodySmall)
                }
            },
            confirmButton = {},
        )
        is InAppPublish.State.Done -> AlertDialog(
            onDismissRequest = { publish.dismiss() },
            title = { Text("Draft story created") },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text("Open it in the builder, check it, then publish it from there. It is private until you do.")
                    s.items.forEach { Text("${it.type}: ${it.title}", Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall) }
                }
            },
            confirmButton = {
                if (s.builderUrl != null) TextButton(onClick = {
                    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(s.builderUrl)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    publish.dismiss()
                }) { Text("Open in the builder") }
            },
            dismissButton = { TextButton(onClick = { publish.dismiss() }) { Text("Close") } },
        )
        is InAppPublish.State.Failed -> AlertDialog(
            onDismissRequest = { publish.dismiss() },
            title = { Text("Couldn't publish") },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(s.message)
                    if (s.items.isNotEmpty()) {
                        Text("These were created before it stopped, and are still in your ArcGIS account:", Modifier.padding(top = 8.dp))
                        s.items.forEach { Text("${it.type}: ${it.title} (${it.id})", Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall) }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { publish.dismiss() }) { Text("Close") } },
        )
    }
}
