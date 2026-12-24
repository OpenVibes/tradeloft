package com.openvibes.tradeloft.logic

import com.openvibes.tradeloft.data.Alert
import java.net.URLDecoder

/** Turns the web app's routes into the names this app's screens go by ("stock:NSE:HAL", "task:3"). */
object Links {
    fun place(route: String?): String? {
        val path = route?.trim()?.takeIf { it.startsWith("#/") }?.removePrefix("#/")?.substringBefore('?') ?: return null
        val head = path.substringBefore('/')
        val rest = decode(path.substringAfter('/', ""))
        return when (head) {
            "stock", "page", "task", "comparison", "compare" -> if (rest.isBlank()) null else "$head:$rest"
            "picks" -> when (rest) {
                "year" -> "picks:year"
                "record" -> "record"
                "screen" -> "screener"
                else -> "picks"
            }
            "research" -> when {
                rest.startsWith("c/") -> "collection:${rest.removePrefix("c/")}"
                rest == "decisions" -> "decisions"
                else -> "research"
            }
            "watchlist", "portfolio", "today", "market", "alerts", "watches", "tasks", "settings" -> head
            "" -> "today"
            else -> null
        }
    }

    /** News alerts link to the story itself; inside the app the stock it is about is the better place. */
    fun place(alert: Alert): String = place(alert.link) ?: alert.id?.let { "stock:$it" } ?: "alerts"

    fun isWeb(url: String?): Boolean = url != null && (url.startsWith("https://") || url.startsWith("http://"))

    private fun decode(text: String): String = try {
        URLDecoder.decode(text.replace("+", "%2B"), "UTF-8")
    } catch (_: IllegalArgumentException) {
        text
    }
}
