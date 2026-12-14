package org.geotrailmaps.ui.map

import android.content.ActivityNotFoundException
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.PhotoCamera
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.geotrailmaps.data.PhotoStore
import org.geotrailmaps.data.PointPhoto
import java.io.File

// PathCast: a point's photos in its sheet. Removing a photo takes it off the point but keeps the
// file. A photo taken with "Take photo" is also copied to the gallery (Pictures/PathCast).

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PhotoRow(
    photos: List<PointPhoto>,
    /** Open the camera as soon as the row is shown (a point just made with + > Photo). */
    startCamera: Boolean = false,
    onCameraStarted: () -> Unit = {},
    /** That camera was backed out of without a photo. */
    onStartCameraCancelled: () -> Unit = {},
    onChange: (List<PointPhoto>) -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    // The callbacks below run after the camera or picker returns: use the photos as they are then.
    val current by rememberUpdatedState(photos)
    val change by rememberUpdatedState(onChange)
    // Survives the app being stopped while the camera is open.
    var cameraFile by rememberSaveable { mutableStateOf<String?>(null) }
    var cameraFromStart by rememberSaveable { mutableStateOf(false) }
    var editing by remember { mutableStateOf<Int?>(null) }
    val room = PointPhoto.MAX_PER_POINT - photos.size

    val signIn = (context.applicationContext as org.geotrailmaps.App).signIn
    LaunchedEffect(Unit) { signIn.fetchProfileName() }

    // A photo just taken is the user's own: their ArcGIS name, else the credit last typed. A gallery photo may be
    // anyone's, so it gets no credit.
    fun add(names: List<String>, fromCamera: Boolean = false) {
        if (names.isEmpty()) return
        val own = signIn.profileName()?.takeIf { PhotoStore.creditsProfileName(context) }?.let { "Photo: $it" }
        val credit = if (fromCamera) own ?: PhotoStore.lastCredit(context) else ""
        change(current + names.map { PointPhoto(it, attribution = credit) })
    }

    val camera = rememberLauncherForActivityResult(org.geotrailmaps.ui.TakePictureWithChosenCamera()) { taken ->
        val file = cameraFile?.let(::File) ?: return@rememberLauncherForActivityResult
        cameraFile = null
        val fromStart = cameraFromStart
        cameraFromStart = false
        if (taken && file.length() > 0) {
            add(listOf(file.name), fromCamera = true)
            scope.launch {
                val saved = withContext(Dispatchers.IO) { PhotoStore.saveToGallery(context, file) }
                if (!saved) Toast.makeText(context, "Photo added to the point, but a copy couldn't be saved to the gallery.", Toast.LENGTH_LONG).show()
            }
        } else {
            file.delete()
            if (fromStart) onStartCameraCancelled()
        }
    }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(PointPhoto.MAX_PER_POINT)) { uris ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        scope.launch {
            val fits = uris.take(PointPhoto.MAX_PER_POINT - current.size)
            val names = withContext(Dispatchers.IO) { fits.mapNotNull { PhotoStore.import(context, it) } }
            add(names)
            val problems = listOfNotNull(
                "${uris.size - fits.size} not added: a point has at most ${PointPhoto.MAX_PER_POINT} photos.".takeIf { uris.size > fits.size },
                "${fits.size - names.size} not added: only JPEG and PNG photos can be used.".takeIf { fits.size > names.size },
            )
            if (problems.isNotEmpty()) Toast.makeText(context, problems.joinToString(" "), Toast.LENGTH_LONG).show()
        }
    }

    fun takePhoto() {
        val file = PhotoStore.newCameraFile(context)
        cameraFile = file.path
        try {
            camera.launch(PhotoStore.uriFor(context, file))
        } catch (e: ActivityNotFoundException) {
            cameraFile = null
            file.delete()
            Toast.makeText(context, "No camera app found.", Toast.LENGTH_LONG).show()
        }
    }
    LaunchedEffect(startCamera) {
        if (startCamera) {
            onCameraStarted()
            if (room > 0) {
                cameraFromStart = true
                takePhoto()
            }
        }
    }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Up to ${PointPhoto.MAX_PER_POINT} photos per location (${photos.size} so far)", style = MaterialTheme.typography.bodyMedium)
        if (photos.isNotEmpty()) {
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                photos.forEachIndexed { i, p ->
                    PhotoThumb(p, 72.dp, Modifier.clickable(onClickLabel = "Edit photo ${i + 1}") { editing = i })
                }
            }
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(enabled = room > 0, onClick = { takePhoto() }) {
                Icon(Icons.Filled.PhotoCamera, null, Modifier.size(18.dp))
                Spacer(Modifier.size(6.dp))
                Text("Take photo")
            }
            OutlinedButton(enabled = room > 0, onClick = {
                gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
            }) {
                Icon(Icons.Filled.PhotoLibrary, null, Modifier.size(18.dp))
                Spacer(Modifier.size(6.dp))
                Text("Add from gallery")
            }
        }
    }

    val index = editing
    val photo = index?.let { photos.getOrNull(it) }
    if (index != null && photo != null) PhotoDialog(
        photo = photo,
        canMoveFirst = index > 0,
        onDone = { edited ->
            if (edited != photo) change(current.mapIndexed { j, p -> if (j == index) edited else p })
            if (edited.attribution != photo.attribution) PhotoStore.setLastCredit(context, edited.attribution.trim())
            editing = null
        },
        onMoveFirst = { edited ->
            change(listOf(edited) + current.filterIndexed { j, _ -> j != index })
            editing = null
        },
        onRemove = {
            change(current.filterIndexed { j, _ -> j != index })
            editing = null
        },
        onDismiss = { editing = null },
    )
}

@Composable
private fun PhotoThumb(photo: PointPhoto, size: Dp, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val px = with(LocalDensity.current) { size.roundToPx() }
    val bitmap by produceState<ImageBitmap?>(null, photo.file, px) {
        value = withContext(Dispatchers.IO) {
            PhotoStore.file(context, photo.file)?.takeIf { it.isFile }?.let { PhotoStore.thumbnail(it, px) }?.asImageBitmap()
        }
    }
    Box(
        modifier.size(size).clip(RoundedCornerShape(8.dp)).background(MaterialTheme.colorScheme.surfaceVariant),
        contentAlignment = Alignment.Center,
    ) {
        val image = bitmap
        if (image != null) Image(image, photo.alt.ifBlank { "Photo" }, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        else Icon(Icons.Filled.Image, "Photo", tint = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** A photo's credit and alt text; also makes it the first photo, or takes it off the point. */
@Composable
private fun PhotoDialog(
    photo: PointPhoto,
    canMoveFirst: Boolean,
    onDone: (PointPhoto) -> Unit,
    onMoveFirst: (PointPhoto) -> Unit,
    onRemove: () -> Unit,
    onDismiss: () -> Unit,
) {
    var credit by remember(photo.file) { mutableStateOf(photo.attribution) }
    var alt by remember(photo.file) { mutableStateOf(photo.alt) }
    fun edited() = photo.copy(attribution = credit.trim(), alt = alt.trim())
    AlertDialog(
        onDismissRequest = { onDone(edited()) },
        title = { Text("Photo") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                PhotoThumb(photo, 200.dp, Modifier.align(Alignment.CenterHorizontally))
                OutlinedTextField(
                    credit, { credit = it },
                    label = { Text("Credit") },
                    placeholder = { Text("photo: Jane Doe") },
                    supportingText = { Text("New photos get the credit typed last.") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    alt, { alt = it },
                    label = { Text("Alt text") },
                    supportingText = { Text("What the photo shows, for people using a screen reader. Can be left for later.") },
                    minLines = 2,
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (canMoveFirst) TextButton(onClick = { onMoveFirst(edited()) }) { Text("Make first") }
                    TextButton(onClick = onRemove) { Text("Remove from point", color = MaterialTheme.colorScheme.error) }
                }
            }
        },
        confirmButton = { TextButton(onClick = { onDone(edited()) }) { Text("Done") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}
