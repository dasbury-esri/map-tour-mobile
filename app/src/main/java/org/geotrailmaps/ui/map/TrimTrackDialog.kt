package org.geotrailmaps.ui.map

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RangeSlider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import org.geotrailmaps.data.Feature
import org.geotrailmaps.data.Formats
import org.geotrailmaps.data.Units
import org.geotrailmaps.geo.Geodesy
import java.text.DateFormat
import java.util.Date
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * PathCast: choose where a recorded track starts and ends. Two handles on a slider run along the
 * track; the sketch above shows what stays (in the track's colour) and what goes (grey). [onTrim]
 * gets the first and last point to keep. Nothing changes until Trim is tapped and confirmed.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TrimTrackDialog(feature: Feature, units: Units, onTrim: (from: Int, to: Int) -> Unit, onDismiss: () -> Unit) {
    val n = feature.points.size
    var from by remember(feature.id) { mutableIntStateOf(0) }
    var to by remember(feature.id) { mutableIntStateOf(n - 1) }
    var confirming by remember(feature.id) { mutableStateOf(false) }
    val times = feature.track?.times.orEmpty()
    val timeFormat = remember { DateFormat.getTimeInstance(DateFormat.SHORT) }
    fun timeAt(i: Int) = times.getOrNull(i)?.let { timeFormat.format(Date(it)) } ?: "no time"
    // Distance along the track to each point, so the labels say how far in each end is.
    val along = remember(feature.points) {
        DoubleArray(n).also { a -> for (i in 1 until n) a[i] = a[i - 1] + Geodesy.distance(feature.points[i - 1], feature.points[i]) }
    }
    val breaks = remember(feature.track) { feature.track?.segmentStarts(n).orEmpty().toSet() }
    val kept = along[to] - along[from]

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Trim track") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                val keptColor = Color(feature.color)
                val goneColor = MaterialTheme.colorScheme.outline
                val startColor = Color(0xFF2E7D32)
                val endColor = Color(0xFFC62828)
                Canvas(
                    Modifier.fillMaxWidth().height(160.dp).semantics {
                        contentDescription = "Sketch of the track: the part kept, and the part to cut"
                    },
                ) {
                    val lats = feature.points.map { it.lat }
                    val lons = feature.points.map { it.lon }
                    val minLon = lons.min()
                    val maxLat = lats.max()
                    val k = cos(Math.toRadians((lats.min() + maxLat) / 2))
                    val w = max((lons.max() - minLon) * k, 1e-9)
                    val h = max(maxLat - lats.min(), 1e-9)
                    val pad = 12f
                    val scale = min((size.width - 2 * pad) / w, (size.height - 2 * pad) / h).toFloat()
                    val left = (size.width - (w * scale).toFloat()) / 2
                    val top = (size.height - (h * scale).toFloat()) / 2
                    fun at(i: Int) = Offset(
                        left + ((feature.points[i].lon - minLon) * k * scale).toFloat(),
                        top + ((maxLat - feature.points[i].lat) * scale).toFloat(),
                    )
                    val goneLine = Path()
                    val keptLine = Path()
                    for (i in 1 until n) {
                        if (i in breaks) continue
                        val path = if (i - 1 >= from && i <= to) keptLine else goneLine
                        val a = at(i - 1)
                        path.moveTo(a.x, a.y)
                        val b = at(i)
                        path.lineTo(b.x, b.y)
                    }
                    drawPath(goneLine, goneColor, style = Stroke(width = 4f, cap = StrokeCap.Round))
                    drawPath(keptLine, keptColor, style = Stroke(width = 6f, cap = StrokeCap.Round))
                    drawCircle(startColor, 10f, at(from))
                    drawCircle(endColor, 10f, at(to))
                }
                RangeSlider(
                    value = from.toFloat()..to.toFloat(),
                    onValueChange = { r ->
                        // Keep at least two points between the handles.
                        val a = r.start.roundToInt().coerceIn(0, n - 2)
                        from = a
                        to = r.endInclusive.roundToInt().coerceIn(a + 1, n - 1)
                    },
                    valueRange = 0f..(n - 1).toFloat(),
                    modifier = Modifier.semantics { contentDescription = "Start and end of the part to keep" },
                )
                EndRow("Start", timeAt(from), Formats.distance(along[from], units), startColor, onBack = { if (from > 0) from-- }, onForward = { if (from < to - 1) from++ })
                EndRow("End", timeAt(to), Formats.distance(along[to], units), endColor, onBack = { if (to > from + 1) to-- }, onForward = { if (to < n - 1) to++ })
                Text(
                    "Keeps ${Formats.distance(kept, units)} of ${Formats.distance(along[n - 1], units)}.",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        },
        confirmButton = {
            TextButton(onClick = { confirming = true }, enabled = from > 0 || to < n - 1) { Text("Trim") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
    if (confirming) {
        AlertDialog(
            onDismissRequest = { confirming = false },
            title = { Text("Cut ${n - (to - from + 1)} points?") },
            text = { Text("The part outside the green and red dots is cut from this track, and from anything you download. \"Undo trim\" in the track's sheet puts it back.") },
            confirmButton = { TextButton(onClick = { confirming = false; onTrim(from, to) }) { Text("Trim") } },
            dismissButton = { TextButton(onClick = { confirming = false }) { Text("Back") } },
        )
    }
}

/** One end of the kept part: its time and how far along the track it is, with buttons to move it a point at a time. */
@Composable
private fun EndRow(label: String, time: String, distance: String, color: Color, onBack: () -> Unit, onForward: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Text("●", color = color, modifier = Modifier.padding(end = 6.dp))
        Text("$label: $time, $distance in", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
        TextButton(onClick = onBack) { Text("◀") }
        TextButton(onClick = onForward) { Text("▶") }
    }
}
