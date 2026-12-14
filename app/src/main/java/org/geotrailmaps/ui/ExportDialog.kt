package org.geotrailmaps.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.triStateToggleable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TriStateCheckbox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.state.ToggleableState
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.geotrailmaps.data.Feature
import org.geotrailmaps.data.FeatureLayer
import org.geotrailmaps.data.LayerKind
import java.util.Locale

/**
 * Picks a file name, a format and (when there's more than one) which features to download.
 * [onDownload] gets the name without extension, KML or not, and the chosen features in their original order.
 * With [onDownloadRaw], a track's [org.geotrailmaps.track.RawPositions] are offered too, as "Raw GPS".
 */
@Composable
fun ExportDialog(
    defaultName: String,
    features: List<Feature>,
    layers: List<FeatureLayer>,
    title: String = "Download features",
    /** GPX suits a single track; KML keeps layers as folders. */
    defaultKml: Boolean = true,
    onDownload: (name: String, kml: Boolean, features: List<Feature>) -> Unit,
    onDismiss: () -> Unit,
    /** Gets the name without extension. */
    onDownloadRaw: ((name: String) -> Unit)? = null,
    /** PathCast: offers "Tour", a trip bundle for the publisher; gets the name without extension and the chosen features. */
    onDownloadTrip: ((name: String, features: List<Feature>, includeMap: Boolean, wholeMap: Boolean, publish: Boolean, smooth: Boolean, saveCopy: Boolean) -> Unit)? = null,
    /** PathCast: offers "Publish to ArcGIS": null = not offered, false = offered but not signed in, true = can publish. */
    canPublish: Boolean? = null,
    /** PathCast: size of the map's PDF, offered as "Include the map" in a trip; null when there is none. */
    mapPdfBytes: Long? = null,
    /** PathCast: only the trip format (with [onDownloadTrip]); the name is the trip's title too. */
    tripOnly: Boolean = false,
    /** Whether each feature starts ticked; the others are listed, to tick if wanted. */
    tickedAtFirst: (Feature) -> Boolean = { true },
    /** PathCast: features to start unticked as well (e.g. from earlier days); counted in the trip's explanation. */
    initiallyUnticked: Set<String> = emptySet(),
) {
    var name by rememberSaveable { mutableStateOf(defaultName) }
    var format by rememberSaveable { mutableStateOf(if (tripOnly) TRIP else if (defaultKml) KML else GPX) }
    val kml = format == KML
    val raw = format == RAW && onDownloadRaw != null
    val trip = format == TRIP && onDownloadTrip != null
    var includeMap by rememberSaveable { mutableStateOf(true) }
    // PathCast: the map's picture shows the area around the trip (sharper) unless the whole map is chosen (softer).
    var wholeMap by rememberSaveable { mutableStateOf(false) }
    // Publishing is the point of "Publish tour…", so it starts ticked there; a copy in Downloads is the extra.
    var publish by rememberSaveable { mutableStateOf(tripOnly) }
    var smooth by rememberSaveable { mutableStateOf(true) }
    var saveCopy by rememberSaveable { mutableStateOf(false) }
    val publishing = canPublish == true && publish
    // The ones unticked, so a feature added while this is open (a track being recorded) is included.
    val unticked = remember {
        mutableStateMapOf<String, Boolean>().apply {
            features.filterNot(tickedAtFirst).forEach { put(it.id, true) }
            initiallyUnticked.forEach { put(it, true) }
        }
    }
    val expanded = remember { mutableStateMapOf<String, Boolean>() }

    // Features drawn in the app (or in a layer that's gone) first, then each layer.
    val groups = remember(features, layers) {
        val others = layers.filter { it.kind != LayerKind.DEFAULT }
        val known = others.map { it.id }.toSet()
        val loose = features.filter { it.layerId !in known }
        (listOf("" to FeatureLayer.default().name) + others.map { it.id to it.name })
            .map { (id, label) -> Triple(id, label, if (id == "") loose else features.filter { it.layerId == id }) }
            .filter { it.third.isNotEmpty() }
    }
    val picked = features.count { it.id !in unticked }
    fun setAll(items: List<Feature>, on: Boolean) = items.forEach { if (on) unticked.remove(it.id) else unticked[it.id] = true }
    val fileName = name.trim().replace(Regex("\\.(trip\\.zip|kml|gpx|csv)$", RegexOption.IGNORE_CASE), "").trim()

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            // One scrolling list, header included: in landscape with the keyboard up there's
            // no room to give the features a list of their own.
            LazyColumn {
                item(key = "header") {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        OutlinedTextField(
                            value = name,
                            onValueChange = { name = it },
                            label = { Text(if (trip) "Title (also the file name)" else "File name") },
                            suffix = { Text(if (raw) ".csv" else if (trip) ".trip.zip" else if (kml) ".kml" else ".gpx") },
                            isError = fileName.isEmpty(),
                            supportingText = if (fileName.isEmpty()) ({ Text(if (trip) "Enter a title" else "Enter a file name") }) else null,
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        val formats = listOf(KML to "KML", GPX to "GPX") + (if (onDownloadRaw != null) listOf(RAW to "Raw GPS") else emptyList()) +
                            if (onDownloadTrip != null) listOf(TRIP to "Tour") else emptyList()
                        if (!tripOnly) SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                            formats.forEachIndexed { i, (f, label) ->
                                SegmentedButton(
                                    selected = format == f || f == GPX && (format == RAW && !raw || format == TRIP && !trip),
                                    onClick = { format = f },
                                    shape = SegmentedButtonDefaults.itemShape(i, formats.size),
                                    // No check mark: three labels have to fit on a small phone.
                                    icon = {},
                                ) { Text(label, maxLines = 1) }
                            }
                        }
                        if (trip) Text(
                            "Your points with their titles, notes and photos, plus lines and tracks." +
                                if (initiallyUnticked.isNotEmpty()) " ${initiallyUnticked.size} from earlier days started unticked; tick them below to include them." else "",
                            style = MaterialTheme.typography.bodySmall,
                        )
                        if (raw) Text(
                            "Every GPS position taken while this track recorded, including those left out of it, with accuracy, speed and bearing (CSV).",
                            style = MaterialTheme.typography.bodySmall,
                        )
                        if (trip && mapPdfBytes != null) CheckRow(if (includeMap) ToggleableState.On else ToggleableState.Off, onClick = { includeMap = !includeMap }) {
                            Text("Include the map (PDF ${"%.1f".format(Locale.US, mapPdfBytes / 1_048_576.0)} MB, and a picture of it)", style = MaterialTheme.typography.bodyMedium)
                        }
                        if (trip && mapPdfBytes != null && includeMap) {
                            Text("Picture of the map, shown under the track:", style = MaterialTheme.typography.bodyMedium)
                            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                                listOf(false to "Around the route", true to "Whole map").forEachIndexed { i, (whole, label) ->
                                    SegmentedButton(
                                        selected = wholeMap == whole,
                                        onClick = { wholeMap = whole },
                                        shape = SegmentedButtonDefaults.itemShape(i, 2),
                                        icon = {},
                                    ) { Text(label, maxLines = 1) }
                                }
                            }
                            Text(
                                if (wholeMap) "All of the map, but softer: the same pixels cover more ground. Use it to see places far from your route."
                                else "Sharp, but only the area around your route. If it's too tight, try again with Whole map.",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        if (trip && canPublish != null) {
                            HorizontalDivider()
                            if (canPublish) CheckRow(if (publish) ToggleableState.On else ToggleableState.Off, onClick = { publish = !publish }) {
                                Text("Publish to ArcGIS", style = MaterialTheme.typography.bodyMedium)
                            } else Text(
                                "To publish from here, sign in first: Settings → ArcGIS → Sign in. Download saves the file to your phone.",
                                style = MaterialTheme.typography.bodySmall,
                            )
                            if (publishing) {
                                CheckRow(if (saveCopy) ToggleableState.On else ToggleableState.Off, onClick = { saveCopy = !saveCopy }) {
                                    Text("Also save a copy to Downloads", style = MaterialTheme.typography.bodyMedium)
                                }
                                CheckRow(if (smooth) ToggleableState.On else ToggleableState.Off, onClick = { smooth = !smooth }) {
                                    Text("Tidy the track (GPS jitter, and wander where you stood still)", style = MaterialTheme.typography.bodyMedium)
                                }
                                Text(
                                    "Makes a private draft story and web map in your ArcGIS account. It carries on if you switch apps or lock the phone.",
                                    style = MaterialTheme.typography.bodySmall,
                                )
                            }
                        }
                        if (features.size > 1 && !raw) {
                            HorizontalDivider()
                            CheckRow(toggleState(picked, features.size), onClick = { setAll(features, picked < features.size) }) {
                                Text("$picked of ${features.size} selected", style = MaterialTheme.typography.bodyMedium)
                            }
                        }
                    }
                }
                if (features.size > 1 && !raw) for ((id, label, items) in groups) {
                    val open = expanded[id] ?: (groups.size == 1)
                    item(key = "layer:$id") {
                        val inGroup = items.count { it.id !in unticked }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CheckRow(
                                toggleState(inGroup, items.size),
                                onClick = { setAll(items, inGroup < items.size) },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text(
                                    "$label ($inGroup/${items.size})",
                                    style = MaterialTheme.typography.titleSmall,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                            IconButton(onClick = { expanded[id] = !open }) {
                                Icon(if (open) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore, if (open) "Collapse $label" else "Expand $label")
                            }
                        }
                    }
                    if (open) items(items, key = { it.id }) { f ->
                        val on = f.id !in unticked
                        CheckRow(ToggleableState(on), onClick = { setAll(listOf(f), !on) }, modifier = Modifier.padding(start = 24.dp)) {
                            Text(f.name.ifBlank { "Unnamed" }, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(
                enabled = fileName.isNotEmpty() && (raw || picked > 0),
                onClick = {
                    val chosen = features.filter { it.id !in unticked }
                    if (raw) onDownloadRaw?.invoke(fileName) else if (trip) onDownloadTrip?.invoke(fileName, chosen, includeMap && mapPdfBytes != null, wholeMap, publishing, smooth, !publishing || saveCopy) else onDownload(fileName, kml, chosen)
                },
            ) { Text(if (trip && publishing) "Publish" else "Download") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

private const val KML = 0
private const val GPX = 1
private const val RAW = 2
private const val TRIP = 3

/** A checkbox and its label as one tap target, read by TalkBack as one checkbox. */
@Composable
private fun CheckRow(state: ToggleableState, onClick: () -> Unit, modifier: Modifier = Modifier, label: @Composable () -> Unit) {
    Row(
        modifier.fillMaxWidth().heightIn(min = 48.dp).triStateToggleable(state, role = Role.Checkbox, onClick = onClick),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        TriStateCheckbox(state = state, onClick = null, modifier = Modifier.padding(horizontal = 12.dp))
        label()
    }
}

private fun toggleState(picked: Int, total: Int) = when (picked) {
    0 -> ToggleableState.Off
    total -> ToggleableState.On
    else -> ToggleableState.Indeterminate
}
