package com.openvibes.tradeloft.data

import java.io.File
import java.io.IOException
import java.security.MessageDigest

/** What was read, and when. [fresh] is false for a copy kept on the phone. */
data class Kept<T>(val value: T, val at: Long, val fresh: Boolean)

/** The last answers worth reading without a connection, as plain files: the time on the first line, then the JSON. */
class Cache(private val folder: File) {
    fun read(path: String): Pair<Long, String>? = try {
        val text = file(path).readText()
        val end = text.indexOf('\n')
        text.substring(0, end).toLong() to text.substring(end + 1)
    } catch (_: IOException) {
        null
    } catch (_: RuntimeException) {
        null
    }

    fun write(path: String, json: String, at: Long) {
        try {
            folder.mkdirs()
            val fresh = File(folder, "new-${Thread.currentThread().id}")
            fresh.writeText("$at\n$json")
            fresh.renameTo(file(path))
            folder.listFiles().orEmpty().sortedByDescending { it.lastModified() }.drop(KEEP).forEach { it.delete() }
        } catch (_: IOException) {
            // A full disk only costs the offline copy.
        }
    }

    fun clear() {
        folder.deleteRecursively()
    }

    private fun file(path: String): File {
        val hash = MessageDigest.getInstance("SHA-256").digest(path.toByteArray())
        return File(folder, hash.take(16).joinToString("") { "%02x".format(it) })
    }

    private companion object {
        const val KEEP = 80
    }
}
