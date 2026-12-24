package com.openvibes.tradeloft

import com.openvibes.tradeloft.data.Duck
import com.openvibes.tradeloft.data.PickRecord
import com.openvibes.tradeloft.data.StockPage
import com.openvibes.tradeloft.data.tidyAddress
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.ui.typed
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

class WordsTest {
    private val zone = ZoneId.of("Asia/Kolkata")
    private val now = Instant.parse("2026-12-24T06:00:00Z")

    @Test fun `trend words are the server's`() {
        assertEquals(listOf("Uptrend", "Uptrend weakening", "Recovering", "Downtrend", "No call yet"), listOf("up", "weakening", "recovering", "down", "none").map(Words::trend))
        val t = sample<StockPage>("stock").trend
        assertEquals(t.word, Words.trend(t.state))
        assertTrue(Words.trendOrder("up") < Words.trendOrder("weakening") && Words.trendOrder("down") < Words.trendOrder("none"))
    }

    @Test fun `a pick that broke today no longer stands out`() {
        assertEquals("Three stocks stand out", Words.standing(3, 0))
        assertEquals("One stock stands out", Words.standing(1, 0))
        assertEquals("Two stocks still stand out", Words.standing(3, 1))
        assertEquals("One stock still stands out", Words.standing(2, 1))
        assertEquals("None of the last plans still holds", Words.standing(2, 2))
        assertEquals("Nothing qualifies right now", Words.standing(0, 0))
    }

    @Test fun `the last line of today counts right`() {
        assertTrue(Words.quiet(0, 0).startsWith("You don't follow any stock yet"))
        assertEquals("That's everything you follow.", Words.quiet(4, 0))
        assertEquals("Nothing changed in the one other stock you follow.", Words.quiet(4, 1))
        assertEquals("Nothing else changed in the other 3 you follow.", Words.quiet(4, 3))
    }

    @Test fun `how long ago`() {
        fun ago(iso: String) = Times.ago(iso, now, zone)
        assertEquals("just now", ago("2026-12-24T05:59:40Z"))
        assertEquals("1 min ago", ago("2026-12-24T05:59:10Z"))
        assertEquals("12 min ago", ago("2026-12-24T05:48:00Z"))
        assertEquals("3 h ago", ago("2026-12-24T02:40:00Z"))
        assertEquals("yesterday 17:30", ago("2026-12-23T12:00:00Z"))
        assertEquals("3 Dec, 14:05", ago("2026-12-03T08:35:00Z"))
        assertEquals("31 Dec 2025, 14:05", ago("2025-12-31T08:35:00Z"))
        assertEquals("", ago("soon"))
        assertEquals("", Times.ago(null, now, zone))
    }

    @Test fun `days ahead`() {
        val today = LocalDate.parse("2026-12-24")
        fun ahead(day: String) = Times.ahead(day, today)
        assertEquals("today", ahead("2026-12-24"))
        assertEquals("tomorrow", ahead("2026-12-25"))
        assertEquals("in 5 days", ahead("2026-12-29"))
        assertEquals("20 Jan 2027", ahead("2027-01-20"))
        assertEquals("18 Dec", ahead("2026-12-18"))
    }

    @Test fun `horizons in numbers and sentences`() {
        val h = sample<StockPage>("stock").view!!.horizons.associateBy { it.h }
        assertTrue(Words.horizonNumber(h.getValue("1M")).toInt() in 1..99)
        assertTrue(Words.horizonNumber(h.getValue("5Y")).endsWith("%"))
        assertTrue(Words.horizonOdds(h.getValue("1D")).contains("in 100 to beat a typical stock"))
        assertTrue(Words.horizonRange(h.getValue("10Y")).startsWith("From "))
    }

    @Test fun `a reason says what was measured`() {
        val d = Duck(1, metric = "roe", metricName = "Return on equity", unit = "%", op = ">", value = 20.0, status = "holding", reading = 30.71)
        assertEquals("Holding: return on equity is 30.7%, needs more than 20.0%", Words.duckReading(d))
        assertEquals("Not measured", Words.duckReading(Duck(2)))
    }

    @Test fun `the record only averages when there is enough`() {
        assertEquals("Too early to say. On 14 of 45 days nothing qualified.", Words.record(PickRecord(note = "Too early to say.", days = 45, daysWithNothing = 14)))
        val r = PickRecord(finished = 36, beatNifty = 16, average = 1.72, averageNifty = 0.77, worst = -6.11, enough = true)
        assertEquals("Of 36 finished picks, 16 did better than NIFTY over the same days. The average pick made +1.7%, NIFTY +0.8%. The worst made −6.1%.", Words.record(r))
    }

    @Test fun `small words`() {
        assertEquals("a, b and c", Words.list(listOf("a", "b", "c")))
        assertEquals("1 stock", Words.plural(1, "stock"))
        assertEquals("1,200 stocks", Words.plural(1200, "stock"))
        assertEquals("every 15 minutes", Words.every(15))
        assertEquals("every 4 hours", Words.every(240))
        assertEquals("NIFTY rose", Words.lower("NIFTY rose"))
        assertEquals("Two reasons. One. Two.", Words.short("Two reasons. - One. - Two. -"))
        assertEquals("The price asks…", Words.short("The price asks, for a lot", 19))
    }

    @Test fun `numbers as people type them`() {
        assertEquals(123456.5, typed(" 1,23,456.5 ")!!, 0.0)
        assertEquals(-20.0, typed("−20")!!, 0.0)
        assertNull(typed("ten"))
    }

    @Test fun `server addresses as people type them`() {
        assertEquals("http://100.64.0.1:8720", tidyAddress(" 100.64.0.1:8720/ "))
        assertEquals("https://loft.example.com", tidyAddress("https://loft.example.com/#/today"))
        assertNull(tidyAddress("not an address"))
        assertNull(tidyAddress(""))
    }
}
