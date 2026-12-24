package com.openvibes.tradeloft.logic

import java.time.DateTimeException
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale

/** Times and days in words. */
object Times {
    private val clock = DateTimeFormatter.ofPattern("HH:mm", Locale.UK)
    private val dayMonth = DateTimeFormatter.ofPattern("d MMM", Locale.UK)
    private val dayMonthYear = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.UK)
    private val monthYear = DateTimeFormatter.ofPattern("MMM yyyy", Locale.UK)

    fun instant(iso: String?): Instant? = try {
        iso?.let(Instant::parse)
    } catch (_: DateTimeException) {
        null
    }

    fun date(day: String?): LocalDate? = try {
        day?.take(10)?.let(LocalDate::parse)
    } catch (_: DateTimeException) {
        null
    }

    /** "14:05" today, "yesterday 14:05", "3 Dec, 14:05" before that. */
    fun at(time: Instant?, now: Instant = Instant.now(), zone: ZoneId = ZoneId.systemDefault()): String {
        val at = time?.atZone(zone) ?: return ""
        val today = now.atZone(zone).toLocalDate()
        return when (ChronoUnit.DAYS.between(at.toLocalDate(), today)) {
            0L -> clock.format(at)
            1L -> "yesterday ${clock.format(at)}"
            else -> "${day(at.toLocalDate(), today)}, ${clock.format(at)}"
        }
    }

    fun ago(iso: String?, now: Instant = Instant.now(), zone: ZoneId = ZoneId.systemDefault()): String {
        val at = instant(iso) ?: return ""
        val s = now.epochSecond - at.epochSecond
        return when {
            s < 45 -> "just now"
            s < 3600 -> "${(s / 60).coerceAtLeast(1)} min ago"
            s < 6 * 3600 -> "${s / 3600} h ago"
            else -> at(at, now, zone)
        }
    }

    fun day(date: LocalDate, today: LocalDate = LocalDate.now()): String = (if (date.year == today.year) dayMonth else dayMonthYear).format(date)

    /** "18 Dec", with the year when it isn't this one. */
    fun day(day: String?, today: LocalDate = LocalDate.now()): String = date(day)?.let { day(it, today) }.orEmpty()

    fun dayWithYear(day: String?): String = date(day)?.format(dayMonthYear).orEmpty()
    fun month(day: String?): String = date(day)?.format(monthYear).orEmpty()

    fun ahead(day: String?, today: LocalDate = LocalDate.now()): String {
        val date = date(day) ?: return ""
        val n = ChronoUnit.DAYS.between(today, date)
        return when {
            n < 0 -> day(date, today)
            n == 0L -> "today"
            n == 1L -> "tomorrow"
            n < 14 -> "in $n days"
            else -> day(date, today)
        }
    }
}
