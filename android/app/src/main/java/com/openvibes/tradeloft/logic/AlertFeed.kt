package com.openvibes.tradeloft.logic

import com.openvibes.tradeloft.data.Alert
import com.openvibes.tradeloft.data.Alerts

/** Where the last read of `/alerts` ended, and the alerts already dealt with. */
data class AlertMemory(val cursor: Int? = null, val seen: List<Int> = emptyList())

object AlertFeed {
    private const val REMEMBERED = 400

    /** The next memory and the alerts to show, oldest first. The first read only notes where the server stands. */
    fun step(memory: AlertMemory, answer: Alerts): Pair<AlertMemory, List<Alert>> {
        val before = memory.cursor
        val newest = maxOf(answer.newest, answer.alerts.maxOfOrNull { it.n } ?: 0)
        // A smaller number than before means another database: its alerts are history, not news.
        if (before == null || newest < before) return AlertMemory(newest, answer.alerts.map { it.n }.takeLast(REMEMBERED)) to emptyList()

        val seen = LinkedHashSet(memory.seen)
        val fresh = answer.alerts.sortedBy { it.n }.filter { it.n > before && seen.add(it.n) && !it.read && it.level != "digest" }
        return AlertMemory(newest, seen.toList().takeLast(REMEMBERED)) to fresh
    }
}
