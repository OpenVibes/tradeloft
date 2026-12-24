package com.openvibes.tradeloft

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import com.openvibes.tradeloft.data.OwnHistory
import com.openvibes.tradeloft.data.Portfolio
import com.openvibes.tradeloft.data.ReadIn
import com.openvibes.tradeloft.data.StockPage
import com.openvibes.tradeloft.data.Today
import com.openvibes.tradeloft.data.Trades
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Own
import com.openvibes.tradeloft.ui.skinOf
import com.openvibes.tradeloft.ui.skins
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

class OwnTest {
    private val p = sample<Portfolio>("portfolio")

    @Test fun `the server's answers can be read`() {
        assertEquals(p.total.count, p.holdings.size)
        assertEquals(p.total.gain, p.total.value - p.total.invested, 0.02)
        assertTrue(p.facts.isNotEmpty() && p.sectors.isNotEmpty() && p.sold.isNotEmpty() && p.currencies.size == 2)
        assertTrue(p.holdings.any { it.currency == "USD" } && p.rate!! > 1)
        assertTrue(sample<OwnHistory>("portfolio_history").points.all { it.size == 4 })
        val trades = sample<Trades>("portfolio_trades").trades
        assertTrue(trades.any { it.side == "sell" } && trades.any { it.date == null } && trades.all { it.quantity > 0 && it.by.isNotBlank() })
        val r = sample<ReadIn>("portfolio_import")
        assertEquals(listOf("new", "new", "differs", "problem"), r.rows.map { it.state })
        assertEquals("2 new trades, 1 that differs from what is written down, 1 line I couldn't read.", Own.readAs(r.kind, r.new, r.same, r.differs, r.problems))
        assertEquals("Nothing in there looks like a holding.", Own.readAs("holdings", 0, 0, 0, 0))
    }

    @Test fun `it is on today and on the stock's page`() {
        assertEquals(p.total.count, sample<Today>("today").portfolio!!.count)
        val h = sample<StockPage>("stock").holding
        assertNotNull(h)
        assertTrue(h!!.quantity > 0 && h.trades.isNotEmpty())
    }

    @Test fun `new prices move the sums along`() {
        assertSame(p.holdings.first(), Own.at(p) { it.quote }.holdings.first())
        assertEquals(p.total, Own.at(p) { null }.total)
        val home = p.holdings.first { it.currency == "INR" }
        val away = p.holdings.first { it.currency == "USD" }
        val next = Own.at(p) { h -> if (h.id == home.id || h.id == away.id) h.quote!!.copy(price = h.quote!!.price + 1) else h.quote }
        val by = home.quantity + away.quantity * p.rate!!
        assertEquals(p.total.value + by, next.total.value, 0.01)
        assertEquals(p.total.gain + by, next.total.gain, 0.01)
        assertEquals(p.total.day!! + by, next.total.day!!, 0.01)
        assertEquals(next.total.day!! / (next.total.value - next.total.day!!) * 100, next.total.dayPct!!, 1e-9)
        val h = next.holdings.first { it.id == home.id }
        assertEquals(home.value!! + home.quantity, h.value!!, 0.01)
        assertEquals((h.value!! - h.invested) / h.invested * 100, h.gainPct!!, 0.01)
    }

    @Test fun `shares and gains in words`() {
        assertEquals(listOf("60", "2.5", "1,00,000", "0.3333", "0"), listOf(60.0, 2.5, 100_000.0, 1 / 3.0, 0.0).map(Own::count))
        assertEquals("+₹24,640, +16.7%", Own.gain(24_639.8, 16.69, "INR"))
        assertEquals("−$12", Own.gain(-12.2, "USD"))
        assertEquals("₹0", Own.gain(0.2, "INR"))
        assertEquals("–", Own.gain(null, "INR"))
    }

    @Test fun `the form says what it comes to`() {
        assertEquals("You paid ₹1,05,000.00.", Own.sum("have", 25.0, 4200.0, null, "INR", null, null))
        assertEquals("You paid ₹1,05,020.00.", Own.sum("buy", 25.0, 4200.0, 20.0, "INR", 10.0, 1.0))
        assertEquals("You got ₹980.00. 6 left.", Own.sum("sell", 4.0, 250.0, 20.0, "INR", 10.0, 1.0))
        assertEquals("You got ₹2,750.00. You only have 10.", Own.sum("sell", 11.0, 250.0, null, "INR", 10.0, 1.0))
        assertEquals("Now: 10 at ₹1.50.", Own.sum("have", null, null, null, "INR", 10.0, 1.5))
        assertEquals("", Own.sum("buy", 5.0, null, null, "INR", 10.0, 1.5))
    }

    @Test fun `sorting keeps every holding`() {
        Own.sorts.forEach { (by, _) -> assertEquals(p.holdings.map { it.id }.toSet(), Own.sorted(p.holdings, by).map { it.id }.toSet()) }
        assertTrue(Own.sorted(p.holdings, "size").zipWithNext().all { (a, b) -> a.weight!! >= b.weight!! })
        assertTrue(Own.sorted(p.holdings, "worst").zipWithNext().all { (a, b) -> a.gainPct!! <= b.gainPct!! })
    }

    @Test fun `links lead to it`() = assertEquals("portfolio", Links.place("#/portfolio"))
}

class SkinTest {
    private fun contrast(a: Color, b: Color): Double {
        val (hi, lo) = listOf(a.luminance() + 0.05, b.luminance() + 0.05).sortedDescending()
        return hi / lo
    }

    @Test fun `the phone decides between white and black`() {
        assertSame(skins["white"], skinOf("device", dark = false))
        assertSame(skins["black"], skinOf("device", dark = true))
        assertSame(skins["black"], skinOf("black", dark = false))
        assertSame(skins["loft"], skinOf("something else", dark = false))
    }

    @Test fun `every text can be read in every colour set`() {
        val faint = mutableListOf<String>()
        skins.forEach { (name, s) ->
            val papers = mapOf("floor" to s.floor, "deep" to s.deep, "panel" to s.panel, "sheet" to s.sheet, "chart" to s.chart)
            val inks = mapOf("chalk" to s.chalk, "quiet" to s.quiet, "up" to s.up, "down" to s.down, "look" to s.look)
            for ((on, paper) in papers) {
                for ((what, ink) in inks) contrast(ink, paper).let { if (it < 4.5) faint += "$name: $what on $on %.2f".format(it) }
                contrast(s.edge, paper).let { if (it < 3) faint += "$name: edge on $on %.2f".format(it) }
            }
            contrast(s.onButton, s.button).let { if (it < 4.5) faint += "$name: button %.2f".format(it) }
            contrast(s.onDuck, s.duck).let { if (it < 4.5) faint += "$name: badge %.2f".format(it) }
        }
        assertEquals(emptyList<String>(), faint)
    }
}
