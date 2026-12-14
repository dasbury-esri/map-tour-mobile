package org.geotrailmaps.ui

import android.text.format.Formatter
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.geotrailmaps.data.CoordinateParser
import org.geotrailmaps.data.MapEntry
import org.geotrailmaps.data.TopoDownloads
import org.geotrailmaps.data.TopoQuad
import org.geotrailmaps.data.TopoSource
import org.geotrailmaps.geo.LatLon

/** Finds a source's quads around a place and downloads them into My Maps. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TopoScreen(source: TopoSource, downloads: TopoDownloads, maps: List<MapEntry>, myLocation: LatLon?, onBack: () -> Unit) {
    BackHandler(onBack = onBack)
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val progress by downloads.progress.collectAsState()
    var where by rememberSaveable { mutableStateOf("") }
    var results by remember { mutableStateOf<List<TopoQuad>?>(null) }
    var busy by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }

    fun search(at: LatLon) {
        if (busy) return
        busy = true
        problem = null
        results = null
        scope.launch {
            try {
                results = downloads.search(source, at)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                problem = "Couldn't search. Check the connection and try again."
            } finally {
                busy = false
            }
        }
    }
    val typed = CoordinateParser.parse(where)

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(source.title) },
                navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") } },
            )
        },
    ) { padding ->
        Column(Modifier.padding(padding).verticalScroll(rememberScrollState())) {
            Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(source.about, style = MaterialTheme.typography.bodyMedium)
                Button(onClick = { myLocation?.let(::search) }, enabled = myLocation != null && !busy) {
                    Text(if (myLocation == null) "Waiting for GPS…" else "Find maps where I am")
                }
                OutlinedTextField(
                    where, { where = it },
                    label = { Text("Or coordinates, like 37.74, -119.59") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                    keyboardActions = KeyboardActions(onSearch = { typed?.let(::search) }),
                    modifier = Modifier.fillMaxWidth(),
                )
                FilledTonalButton(onClick = { typed?.let(::search) }, enabled = typed != null && !busy) { Text("Find maps there") }
                if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                problem?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                if (results?.isEmpty() == true) Text(source.nothingThere)
            }
            for (quad in results.orEmpty()) {
                val arriving = quad.mapName in progress
                val done = progress[quad.mapName]
                ListItem(
                    headlineContent = { Text(quad.name) },
                    supportingContent = {
                        Column {
                            Text(
                                if (quad.bytes > 0) "${quad.detail} · ${Formatter.formatShortFileSize(context, quad.bytes)}" else quad.detail,
                            )
                            if (arriving) {
                                if (done == null) LinearProgressIndicator(Modifier.fillMaxWidth())
                                else LinearProgressIndicator({ done }, Modifier.fillMaxWidth())
                            }
                        }
                    },
                    trailingContent = {
                        when {
                            maps.any { it.name == quad.mapName } -> Text("In My Maps")
                            arriving -> TextButton(onClick = { downloads.cancel(quad.mapName) }) { Text("Cancel") }
                            else -> FilledTonalButton(onClick = { downloads.download(quad) }) { Text("Download") }
                        }
                    },
                )
            }
        }
    }
}
