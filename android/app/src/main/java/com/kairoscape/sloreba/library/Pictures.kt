package com.kairoscape.sloreba.library

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import android.os.Build
import android.provider.DocumentsContract
import android.provider.DocumentsContract.Document
import androidx.core.content.edit
import androidx.core.net.toUri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import kotlin.math.max
import kotlin.math.roundToInt

private const val MOST = 3000                    // pictures; more only takes longer to look through
private const val WIDE = 1080
private const val HIGH = 1600

/** A folder of the owner's pictures, for songs without a cover of their own. They are only shown in the app. */
object Pictures {
    /** all: null while they are still being looked up. */
    data class Folder(val tree: Uri, val name: String, val all: List<Uri>? = null)

    private val state = MutableStateFlow<Folder?>(null)
    val folder: StateFlow<Folder?> = state.asStateFlow()

    private val changing = MutableStateFlow(false)
    /** Whether another one comes while the song still plays. */
    val change: StateFlow<Boolean> = changing.asStateFlow()

    fun load(context: Context) {
        val kept = store(context)
        changing.value = kept.getBoolean("change", false)
        state.value = kept.getString("folder", null)?.let { Folder(it.toUri(), kept.getString("name", null).orEmpty()) }
    }

    fun change(context: Context, on: Boolean) {
        changing.value = on
        store(context).edit { putBoolean("change", on) }
    }

    /** Android lets us read this one folder from now on, also after a restart. null: no folder. */
    fun choose(context: Context, tree: Uri?) {
        val before = state.value?.tree
        if (tree != null) try {
            context.contentResolver.takePersistableUriPermission(tree, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (_: SecurityException) {         // some storage can't be kept: then it is there until the app is closed
        }
        if (before != null && before != tree) try {
            context.contentResolver.releasePersistableUriPermission(before, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        } catch (_: SecurityException) {         // it was already taken back
        }
        state.value = tree?.let { Folder(it, "") }
        store(context).edit { if (tree == null) remove("folder").remove("name") else putString("folder", tree.toString()).remove("name") }
    }

    /** Look what is in the folder now. */
    suspend fun read(context: Context) {
        val tree = state.value?.tree ?: return
        val (name, all) = withContext(Dispatchers.IO) { nameOf(context, tree) to list(context, tree) }
        if (state.value?.tree != tree) return    // another one was chosen meanwhile
        val shown = name ?: state.value?.name.orEmpty()
        state.value = Folder(tree, shown, all)
        store(context).edit { putString("name", shown) }
    }

    private fun nameOf(context: Context, tree: Uri): String? = quietly {
        val top = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree))
        context.contentResolver.query(top, arrayOf(Document.COLUMN_DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }
    }

    private fun list(context: Context, tree: Uri): List<Uri> {
        val found = ArrayList<Uri>()
        val folders = ArrayDeque(listOfNotNull(quietly { DocumentsContract.getTreeDocumentId(tree) }))
        val seen = folders.toHashSet()
        while (folders.isNotEmpty() && found.size < MOST) quietly {
            val inside = DocumentsContract.buildChildDocumentsUriUsingTree(tree, folders.removeFirst())
            context.contentResolver.query(inside, arrayOf(Document.COLUMN_DOCUMENT_ID, Document.COLUMN_MIME_TYPE), null, null, null)?.use { c ->
                while (c.moveToNext() && found.size < MOST) {
                    val id = c.getString(0)
                    val kind = c.getString(1).orEmpty()
                    if (kind == Document.MIME_TYPE_DIR) {
                        if (seen.add(id)) folders += id
                    } else if (kind.startsWith("image/") && "svg" !in kind) found += DocumentsContract.buildDocumentUriUsingTree(tree, id)
                }
            }
        }
        return found
    }

    /** One of them, upright and not larger than a screen needs. null: gone, or not a picture after all. */
    fun open(context: Context, picture: Uri): Bitmap? = quietly {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            ImageDecoder.decodeBitmap(ImageDecoder.createSource(context.contentResolver, picture)) { decoder, info, _ ->
                decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                val k = smaller(info.size.width, info.size.height)
                if (k < 1) decoder.setTargetSize(max(1, (info.size.width * k).roundToInt()), max(1, (info.size.height * k).roundToInt()))
            }
        } else older(context, picture)
    }

    private fun older(context: Context, picture: Uri): Bitmap? {
        fun <T> stream(use: (java.io.InputStream) -> T): T? = context.contentResolver.openInputStream(picture)?.use(use)
        val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        stream { BitmapFactory.decodeStream(it, null, size) }
        if (size.outWidth <= 0) return null
        val image = stream {
            BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = (1 / smaller(size.outWidth, size.outHeight)).toInt() })
        } ?: return null
        val turn = when (stream { ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, 0) }) {
            ExifInterface.ORIENTATION_ROTATE_90 -> 90f
            ExifInterface.ORIENTATION_ROTATE_180 -> 180f
            ExifInterface.ORIENTATION_ROTATE_270 -> 270f
            else -> return image
        }
        return Bitmap.createBitmap(image, 0, 0, image.width, image.height, Matrix().apply { setRotate(turn) }, true)
    }

    private fun smaller(w: Int, h: Int): Float = max(WIDE / w.toFloat(), HIGH / h.toFloat()).coerceAtMost(1f)

    /** A folder can be moved, a card taken out, the permission taken back: then there simply is no picture. */
    private fun <T> quietly(work: () -> T?): T? = try {
        work()
    } catch (_: java.io.IOException) {
        null
    } catch (_: RuntimeException) {              // each kind of storage has its own way to say no
        null
    } catch (_: OutOfMemoryError) {
        null
    }

    private fun store(context: Context) = context.getSharedPreferences("pictures", Context.MODE_PRIVATE)
}

/**
 * Which picture a song gets: always the same one, and after it (turn 1, 2, ...) all the others before one comes
 * again. By chance, but nothing has to be remembered, and new pictures in the folder change few songs.
 */
fun pictureFor(song: Long, turn: Int, pictures: List<String>): Int {
    if (pictures.isEmpty()) return -1
    if (turn == 0) return pictures.indices.maxBy { chance(song, pictures[it]) }
    return pictures.indices.sortedByDescending { chance(song, pictures[it]) }[turn % pictures.size]
}

private fun chance(song: Long, picture: String): Long {
    var x = song * -0x61c8864680b583ebL
    for (c in picture) x = (x xor c.code.toLong()) * 0x100000001b3L
    x = (x xor (x ushr 30)) * -0x40a7b892e31b1a47L
    x = (x xor (x ushr 27)) * -0x6b2fb644ecceee15L
    return x xor (x ushr 31)
}
