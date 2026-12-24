package com.openvibes.tradeloft

import com.openvibes.tradeloft.data.Alert
import com.openvibes.tradeloft.data.Alerts
import com.openvibes.tradeloft.logic.AlertFeed
import com.openvibes.tradeloft.logic.AlertMemory
import com.openvibes.tradeloft.logic.Links
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AlertFeedTest {
    private fun answer(vararg n: Int, newest: Int = n.maxOrNull() ?: 0) = Alerts(n.map { Alert(it, title = "Alert $it") }, unread = n.size, newest = newest)

    @Test fun `the first read only sets the cursor`() {
        val (memory, show) = AlertFeed.step(AlertMemory(), sample("alerts"))
        assertTrue(show.isEmpty())
        assertEquals(sample<Alerts>("alerts").newest, memory.cursor)
    }

    @Test fun `new ones come oldest first and only once`() {
        val (first, _) = AlertFeed.step(AlertMemory(), answer(1, 2))
        val (second, show) = AlertFeed.step(first, answer(4, 3))
        assertEquals(listOf(3, 4), show.map { it.n })
        assertTrue(AlertFeed.step(second, answer(4, 3)).second.isEmpty())
        // The same answer read against an older cursor, as when two readers overlap.
        assertTrue(AlertFeed.step(second.copy(cursor = 2), answer(4, 3)).second.isEmpty())
    }

    @Test fun `an empty answer still moves the cursor`() = assertEquals(9, AlertFeed.step(AlertMemory(5), answer(newest = 9)).first.cursor)

    @Test fun `what was read elsewhere stays quiet`() {
        val read = Alerts(listOf(Alert(6, read = true), Alert(7)), newest = 7)
        assertEquals(listOf(7), AlertFeed.step(AlertMemory(5), read).second.map { it.n })
    }

    @Test fun `what waits for the daily note never rings`() {
        val some = Alerts(listOf(Alert(6, level = "digest"), Alert(7, level = "today")), newest = 7)
        assertEquals(listOf(7), AlertFeed.step(AlertMemory(5), some).second.map { it.n })
    }

    @Test fun `another database starts over in silence`() {
        val (memory, show) = AlertFeed.step(AlertMemory(500, listOf(499, 500)), answer(1, 2, 3))
        assertTrue(show.isEmpty())
        assertEquals(3, memory.cursor)
        assertEquals(listOf(4), AlertFeed.step(memory, answer(4)).second.map { it.n })
    }

    @Test fun `the memory stays small`() {
        val (memory, show) = AlertFeed.step(AlertMemory(0), answer(*IntArray(900) { it + 1 }))
        assertEquals(900, show.size)
        assertEquals(400, memory.seen.size)
        assertEquals(900, memory.seen.last())
    }

    @Test fun `links lead to screens`() {
        assertEquals("stock:NSE:HAL", Links.place("#/stock/NSE:HAL"))
        assertEquals("stock:NSE:M&M", Links.place("#/stock/NSE%3AM%26M"))
        assertEquals("page:the-case", Links.place("#/page/the-case"))
        assertEquals("task:3", Links.place("#/task/3"))
        assertEquals("picks:year", Links.place("#/picks/year"))
        assertEquals("collection:defence", Links.place("#/research/c/defence"))
        assertNull(Links.place("https://example.com/news/1"))
        assertEquals("stock:NSE:HAL", Links.place(Alert(1, id = "NSE:HAL", link = "https://example.com/news/1")))
        assertEquals("alerts", Links.place(Alert(1)))
    }
}
