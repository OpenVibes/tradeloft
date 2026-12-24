package com.openvibes.tradeloft.service

import android.content.Context
import androidx.core.content.edit
import com.openvibes.tradeloft.data.Api
import com.openvibes.tradeloft.logic.AlertFeed
import com.openvibes.tradeloft.logic.AlertMemory
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/** Reads `/alerts` for the worker and for Live. One memory and one lock, so nothing shows twice. */
class FeedSync(context: Context, private val api: () -> Api?, private val notifier: Notifier) {
    private val prefs = context.getSharedPreferences("tradeloft_feed", Context.MODE_PRIVATE)
    private val lock = Mutex()

    /** Throws ApiError when the server can't be read. */
    suspend fun run() = lock.withLock {
        withContext(Dispatchers.IO) {
            val client = api() ?: return@withContext
            val memory = load()
            val answer = client.alerts(since = memory.cursor ?: 0, limit = 100)
            if (api() == null) return@withContext
            val (next, fresh) = AlertFeed.step(memory, answer)
            save(next)
            if (answer.unread == 0) notifier.clearAlerts()
            notifier.show(fresh)
        }
    }

    suspend fun reset() = lock.withLock { prefs.edit(commit = true) { clear() } }

    private fun load() = AlertMemory(
        prefs.getInt("cursor", -1).takeIf { it >= 0 },
        prefs.getString("seen", "").orEmpty().split(',').mapNotNull { it.toIntOrNull() },
    )

    private fun save(memory: AlertMemory) = prefs.edit(commit = true) {
        putInt("cursor", memory.cursor ?: -1)
        putString("seen", memory.seen.joinToString(","))
    }
}
