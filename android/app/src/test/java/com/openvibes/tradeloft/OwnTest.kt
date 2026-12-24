package com.openvibes.tradeloft

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import com.openvibes.tradeloft.data.CoinPrice
import com.openvibes.tradeloft.data.Coins
import com.openvibes.tradeloft.data.OwnHistory
import com.openvibes.tradeloft.data.Paid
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
        assertTrue(p.facts.isNotEmpty() && p.sectors.isNotEmpty() && p.sold.isNotEmpty() && p.currencies.size == 3)
        assertTrue(p.holdings.any { it.currency == "USD" } && p.rate!! > 1)
        assertTrue(sample<OwnHistory>("portfolio_history").points.all { it.size == 4 })
        val trades = sample<Trades>("portfolio_trades").trades
        val sol = trades.first { it.symbol == "SOL" }
        assertEquals("1.6 for USDT 192.60", "${Own.coins(sol.quantity)} for ${Own.given(listOf(Paid(sol.currency, sol.total)))}")
        val coins = sample<Coins>("coins")
        assertTrue(coins.coins.first().symbol == "BTC" && coins.currencies.first().code == "INR" && sample<CoinPrice>("coin").here!! > 1000)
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
        val home = p.holdings.first { it.currency == "INR" && !it.coin }
        val away = p.holdings.first { it.currency == "USD" && !it.coin }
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

    @Test fun `a coin's dollars become what was paid`() {
        val coin = p.holdings.first { it.symbol == "BTC" }
        assertTrue(coin.currency == "INR" && coin.quoted == "USD" && coin.instrument.currency == "USD" && coin.fx > 1)
        val next = Own.at(p) { h -> if (h.id == coin.id) h.quote!!.copy(price = h.quote!!.price + 1000) else h.quote }
        val by = 1000 * coin.quantity * coin.fx
        assertEquals(coin.value!! + by, next.holdings.first { it.id == coin.id }.value!!, 0.01)
        assertEquals(p.total.value + by, next.total.value, 0.01)
        assertEquals(p.parts.getValue("crypto").value + by, next.parts.getValue("crypto").value, 0.01)
        assertEquals(p.parts.getValue("stocks"), next.parts.getValue("stocks"))
        val tether = p.holdings.first { it.symbol == "SOL" }
        val more = Own.at(p) { h -> if (h.id == tether.id) h.quote!!.copy(price = h.quote!!.price + 1) else h.quote }
        assertEquals(tether.value!! + tether.quantity, more.holdings.first { it.id == tether.id }.value!!, 0.01)
        assertEquals(p.total.value + tether.quantity * p.rate!!, more.total.value, 0.05)
    }

    @Test fun `a coin in words`() {
        assertEquals(listOf("0.00015", "1.6", "15,00,000", "0.00000000012", "0"), listOf(0.00015, 1.6, 1_500_000.0, 1.2e-10, 0.0).map(Own::coins))
        assertEquals("₹1,500 and USDT 20.50", Own.given(listOf(Paid("INR", 1500.0), Paid("USDT", 20.5))))
        fun say(kind: String, q: Double?, t: Double?, one: Double? = 8_000_000.0, has: Double? = null) = Own.coinSum(kind, "BTC", q, t, "INR", one, has, listOf(Paid("INR", 900.0)))
        assertEquals("You paid ₹75,00,000 for one BTC. One BTC is ₹80,00,000 now, so yours is worth ₹1,600.00.", say("buy", 0.0002, 1500.0))
        assertTrue(say("have", 0.0002, 7_500_000.0).endsWith("Write the sum for all of it, not the price of one coin."))
        assertEquals("One BTC is ₹80,00,000 now.", say("have", null, null))
        assertEquals("You sold at ₹75,00,000 for one BTC. One BTC is ₹80,00,000 now. You only have 0.0001.", say("sell", 0.0002, 1500.0, has = 0.0001))
        assertEquals("You sold at ₹80,00,000 for one BTC. 0.0001 BTC left.", say("sell", 0.0001, 800.0, one = null, has = 0.0002))
        assertEquals("This replaces what is written down about it now: 0.0001 BTC for ₹900.", say("have", null, null, one = null, has = 0.0001))
        assertEquals("", say("buy", null, null, one = null))
    }

    @Test fun `shares and gains in words`() {
        assertEquals(listOf("60", "2.5", "1,00,000", "0.3333", "0"), listOf(60.0, 2.5, 100_000.0, 1 / 3.0, 0.0).map(Own::count))
        assertEquals("+₹24,640, +16.7%", Own.gain(24_639.8, 16.69, "INR"))
        assertEquals(listOf("−$12.20", "−$1,240", "+$0.05", "$0.00"), listOf(-12.2, -1240.4, 0.05, 0.001).map { Own.gain(it, "USD") })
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
