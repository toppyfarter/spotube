package com.streamvault.app.data

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream

data class SavedTrack(
    val uri: Uri,
    val path: String,
    val fileName: String
)

class MusicSaver(private val context: Context) {

    fun cleanName(raw: String): String {
        val cleaned = raw.replace(Regex("[<>:\"/\\\\|?*]+"), "_").trim()
        return cleaned.ifEmpty { "Track" }
    }

    suspend fun save(
        input: InputStream,
        title: String,
        artist: String,
        ext: String,
        mimeType: String
    ): SavedTrack = withContext(Dispatchers.IO) {
        val base = cleanName(if (artist.isNotBlank()) "$artist - $title" else title)
        val fileName = "$base.$ext"
        val folder = "${Environment.DIRECTORY_MUSIC}/StreamVault"

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val values = ContentValues().apply {
                put(MediaStore.Audio.Media.DISPLAY_NAME, fileName)
                put(MediaStore.Audio.Media.MIME_TYPE, mimeType)
                put(MediaStore.Audio.Media.TITLE, title)
                if (artist.isNotBlank()) {
                    put(MediaStore.Audio.Media.ARTIST, artist)
                }
                put(MediaStore.Audio.Media.RELATIVE_PATH, folder)
                put(MediaStore.Audio.Media.IS_PENDING, 1)
            }

            val resolver = context.contentResolver
            val uri = resolver.insert(
                MediaStore.Audio.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY),
                values
            ) ?: throw IllegalStateException("Could not open Music folder")

            try {
                resolver.openOutputStream(uri)?.use { out -> input.copyTo(out) }
                    ?: throw IllegalStateException("Could not write file")

                val done = ContentValues().apply {
                    put(MediaStore.Audio.Media.IS_PENDING, 0)
                }
                resolver.update(uri, done, null, null)

                SavedTrack(uri, "/storage/emulated/0/$folder/$fileName", fileName)
            } catch (err: Throwable) {
                resolver.delete(uri, null, null)
                throw err
            }
        } else {
            @Suppress("DEPRECATION")
            val dir = File(
                Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MUSIC),
                "StreamVault"
            )
            if (!dir.exists()) dir.mkdirs()
            val file = File(dir, fileName)
            FileOutputStream(file).use { out -> input.copyTo(out) }
            SavedTrack(Uri.fromFile(file), file.absolutePath, fileName)
        }
    }
}
