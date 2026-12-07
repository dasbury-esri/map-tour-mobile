package org.geotrailmaps.ui.map

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import kotlinx.coroutines.launch
import org.geotrailmaps.publish.InAppPublish

/** PathCast: progress and result of publishing from inside the app. Shows nothing when idle. */
@Composable
fun PublishProgressDialog(publish: InAppPublish) {
    val state by publish.state.collectAsState()
    val context = LocalContext.current
    val running = state is InAppPublish.State.Running
    // Without notifications the publish still runs in the background, but says nothing when it ends: ask once it starts.
    val askToNotify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    LaunchedEffect(running) {
        if (running && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            askToNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }
    when (val s = state) {
        InAppPublish.State.Idle -> Unit
        is InAppPublish.State.Running -> AlertDialog(
            onDismissRequest = {},
            title = { Text("Publishing to ArcGIS") },
            text = {
                Column {
                    Text("You can switch to another app or lock the phone; a notification says when it is done.")
                    LinearProgressIndicator(Modifier.padding(top = 12.dp))
                    Text(s.log.lines().takeLast(8).joinToString("\n"), Modifier.padding(top = 12.dp), style = MaterialTheme.typography.bodySmall)
                }
            },
            confirmButton = {},
            dismissButton = {
                TextButton(enabled = !s.cancelling, onClick = { publish.cancel() }) { Text(if (s.cancelling) "Cancelling…" else "Cancel") }
            },
        )
        is InAppPublish.State.Done -> {
            // The StoryMaps builder refuses a phone ("This screen size is too small", seen 2026-12-07, portrait and
            // landscape), so on a small screen the link is offered to send to a computer instead. The limit here is a
            // guess at a tablet; Esri's own figure was not looked up.
            val config = LocalConfiguration.current
            val story = s.items.any { it.type == "StoryMap" }
            val builderFits = config.smallestScreenWidthDp >= 600 && maxOf(config.screenWidthDp, config.screenHeightDp) >= 1024
            val url = s.builderUrl
            AlertDialog(
                onDismissRequest = { publish.dismiss() },
                title = { Text(if (story) "Draft story created" else "Web map created") },
                text = {
                    Column(Modifier.verticalScroll(rememberScrollState())) {
                        Text(
                            when {
                                !story -> "It is private until you share it."
                                builderFits -> "Open it in the builder, check it, then publish it from there. It is private until you do."
                                else -> "The StoryMaps builder needs a bigger screen than this one. Finish the story on a computer: sign in at " +
                                    "storymaps.arcgis.com with the same account, or send yourself the link. It is private until you publish it."
                            },
                        )
                        s.items.forEach { Text("${it.type}: ${it.title}", Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall) }
                    }
                },
                confirmButton = {
                    if (url != null && (!story || builderFits)) TextButton(onClick = {
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                        publish.dismiss()
                    }) { Text(if (story) "Open in the builder" else "Open the web map") }
                    else if (url != null) TextButton(onClick = {
                        val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, url)
                        context.startActivity(Intent.createChooser(send, "Send the story's link").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    }) { Text("Share link…") }
                },
                dismissButton = {
                    Row {
                        if (url != null && story && !builderFits) TextButton(onClick = {
                            context.getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText("Story link", url))
                        }) { Text("Copy link") }
                        TextButton(onClick = { publish.dismiss() }) { Text("Close") }
                    }
                },
            )
        }
        is InAppPublish.State.Failed -> {
            // Without a copy in Downloads, a failed or cancelled publish would leave the user nothing to retry with.
            var copy by remember(s) { mutableStateOf<String?>(null) }
            val scope = rememberCoroutineScope()
            AlertDialog(
                onDismissRequest = { publish.dismiss() },
                title = { Text(if (s.cancelled) "Publish cancelled" else "Couldn't publish") },
                text = {
                    Column(Modifier.verticalScroll(rememberScrollState())) {
                        Text(s.message)
                        if (s.items.isNotEmpty()) {
                            Text("These were created before it stopped, and are still in your ArcGIS account:", Modifier.padding(top = 8.dp))
                            s.items.forEach { Text("${it.type}: ${it.title} (${it.id})", Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall) }
                        }
                        copy?.let { Text(it, Modifier.padding(top = 8.dp)) }
                    }
                },
                confirmButton = { TextButton(onClick = { publish.dismiss() }) { Text("Close") } },
                dismissButton = {
                    if (copy == null && publish.canSaveCopy()) TextButton(onClick = {
                        scope.launch { copy = publish.saveCopy()?.let { "Saved $it to Downloads." } ?: "Couldn't save a copy." }
                    }) { Text("Save a copy") }
                },
            )
        }
    }
}
