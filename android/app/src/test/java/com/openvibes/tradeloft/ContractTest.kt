package com.openvibes.tradeloft

import com.openvibes.tradeloft.data.Alert
import com.openvibes.tradeloft.data.Breadth
import com.openvibes.tradeloft.data.CoinPrice
import com.openvibes.tradeloft.data.Coins
import com.openvibes.tradeloft.data.Company
import com.openvibes.tradeloft.data.CompareItem
import com.openvibes.tradeloft.data.Compared
import com.openvibes.tradeloft.data.Comparison
import com.openvibes.tradeloft.data.Decision
import com.openvibes.tradeloft.data.Driver
import com.openvibes.tradeloft.data.Duck
import com.openvibes.tradeloft.data.Explain
import com.openvibes.tradeloft.data.Fact
import com.openvibes.tradeloft.data.Horizon
import com.openvibes.tradeloft.data.LoftJson
import com.openvibes.tradeloft.data.Page
import com.openvibes.tradeloft.data.PickRecord
import com.openvibes.tradeloft.data.Picks
import com.openvibes.tradeloft.data.Plan
import com.openvibes.tradeloft.data.Portfolio
import com.openvibes.tradeloft.data.Provider
import com.openvibes.tradeloft.data.Quote
import com.openvibes.tradeloft.data.ReadIn
import com.openvibes.tradeloft.data.Ripple
import com.openvibes.tradeloft.data.RippleTest
import com.openvibes.tradeloft.data.Sector
import com.openvibes.tradeloft.data.Source
import com.openvibes.tradeloft.data.Story
import com.openvibes.tradeloft.data.AgentTask
import com.openvibes.tradeloft.data.Tile
import com.openvibes.tradeloft.data.Today
import com.openvibes.tradeloft.data.Trade
import com.openvibes.tradeloft.data.Trend
import com.openvibes.tradeloft.data.Version
import com.openvibes.tradeloft.data.View
import com.openvibes.tradeloft.data.Watch
import com.openvibes.tradeloft.data.WatchKind
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.decodeFromJsonElement
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Every JSON sample of CONTRACT.md, in its order there. */
class ContractTest {
    private val lines = resource("contract.jsonl").trim().lines().map { LoftJson.decodeFromString<JsonObject>(it) }

    private inline fun <reified T> whole(n: Int): T = LoftJson.decodeFromJsonElement(lines[n - 1])
    private inline fun <reified T> part(n: Int, key: String): T = LoftJson.decodeFromJsonElement(lines[n - 1].getValue(key))

    @Test fun `there are as many samples as this test reads`() = assertEquals(33, lines.size)

    @Test fun quote() {
        val q = whole<Quote>(1)
        assertEquals(5065.29, q.price, 0.0)
        assertEquals(5.264, q.pct!!, 0.0)
        assertEquals("demo", q.source)
    }

    @Test fun tile() {
        val t = whole<Tile>(2)
        assertEquals("weakening", t.trend!!.state)
        assertEquals(4, t.trend!!.pointUp)
        assertEquals(8.1, t.past["1W"]!!, 0.0)
        assertTrue(t.instrument.canPlan)
    }

    @Test fun story() {
        val s = whole<Story>(3)
        assertEquals(2, s.lean)
        assertEquals("NSE:TEJORA", s.about.single().id)
    }

    @Test fun horizons() {
        val day = whole<Horizon>(4)
        assertEquals(51.1, day.chance!!, 0.0)
        assertEquals("up", day.why.first().way)
        assertEquals(-2.322, day.range!!.lowPct!!, 0.0)
        val years = whole<Horizon>(5)
        assertNull(years.chance)
        assertEquals(13.8, years.case!!.cases.middle.aYear, 0.0)
        assertEquals(17.8, years.case!!.needs.growth!!, 0.0)
    }

    @Test fun alert() {
        val a = whole<Alert>(6)
        assertEquals("today", a.level)
        assertEquals("#/market", a.link)
    }

    @Test fun task() {
        val t = whole<AgentTask>(7)
        assertEquals("done", t.status)
        assertTrue(t.notes.isNotEmpty())
    }

    @Test fun page() {
        val p = whole<Page>(8)
        assertTrue(p.isDraft)
        assertEquals("is-tejora-s-order-book-already-in-the-price", p.slug)
        val facts = part<List<Fact>>(26, "facts")
        assertTrue(facts.isNotEmpty() && facts.all { it.text.isNotBlank() })
        assertTrue(part<List<Source>>(26, "sources").all { it.url.isNotBlank() })
        assertTrue(part<List<Version>>(26, "versions").all { it.version > 0 })
    }

    @Test fun duck() {
        val d = whole<Duck>(9)
        assertTrue(d.measured)
        assertEquals("holding", d.status)
        assertEquals(30.71, d.reading!!, 0.0)
    }

    @Test fun today() {
        val t = whole<Today>(10)
        assertEquals("open", t.session.state)
        assertEquals("Uptrend", t.regime.label)
        assertTrue(t.following > 0)
    }

    @Test fun market() {
        assertEquals(61, part<Breadth>(11, "breadth").up)
        assertEquals(1161, part<RippleTest>(11, "ripple").tested)
        assertEquals("Metal", part<List<Sector>>(12, "sectors").first().name)
        assertEquals("IT services", part<List<Driver>>(13, "drivers").first().links.first().name)
    }

    @Test fun stock() {
        val trend = part<Trend>(14, "trend")
        assertEquals("weakening", trend.state)
        assertEquals("down", trend.early!!.way)
        assertEquals(4812.0, part<View>(15, "view").price!!, 0.0)
        val company = part<Company>(16, "company")
        assertTrue(company.have)
        assertEquals(36.386, company.metrics.getValue("pe").value!!, 0.0)
        assertEquals(3.3, part<Explain>(17, "explain").times!!, 0.0)
        assertEquals(0.04, part<List<Ripple>>(18, "ripple").first().usualPct!!, 0.0)
    }

    @Test fun plan() {
        val p = whole<Plan>(19)
        assertTrue(p.trigger > p.stop && p.target > p.trigger)
        assertTrue(p.quantity > 0)
        assertNotNull(p.odds)
    }

    @Test fun compare() {
        val d = whole<Compared>(20)
        assertTrue(d.ids.size >= 2)
        assertTrue(d.items.first<CompareItem>().symbol.isNotBlank())
        assertTrue(d.table.isNotEmpty() && d.lines.series.isNotEmpty() && d.best.isNotEmpty())
        val saved = whole<Comparison>(21)
        assertTrue(saved.cells.first().q.isNotBlank())
    }

    @Test fun picks() {
        val p = whole<Picks>(22)
        assertEquals("Stocks read" to 497, p.gates.first())
        assertEquals("Results in 3 trading days", p.near.first().missing)
        val r = whole<PickRecord>(23)
        assertTrue(r.enough)
        assertEquals(16, r.beatNifty)
    }

    @Test fun watches() {
        assertTrue(whole<Watch>(24).everyMinutes > 0)
        val kinds = whole<Map<String, WatchKind>>(25)
        assertTrue(kinds.keys.containsAll(listOf("trend", "price", "news", "agent")))
        assertEquals(1, kinds.getValue("price").every)
    }

    @Test fun decision() = assertTrue(whole<Decision>(27).reason.isNotBlank())

    @Test fun portfolio() {
        val p = whole<Portfolio>(29)
        val (stock, coin) = p.holdings
        assertEquals("NIFTY 50", stock.beside!!.market)
        assertTrue(coin.coin && coin.currency == "INR" && coin.quoted == "USD" && coin.paid.single().amount > 0 && p.has["crypto"]!! > 0 && p.parts["crypto"]!!.value > 0)
        assertTrue(p.total.value > 0 && p.rate!! > 0)
        val t = whole<Trade>(30)
        assertTrue(t.kind == "crypto" && t.currency == "USDT" && t.total > 0)
        assertNotNull(t.date)
        assertEquals(listOf("BTC", "ETH"), whole<Coins>(32).coins.map { it.symbol })
        assertTrue(whole<CoinPrice>(33).here!! > whole<CoinPrice>(33).price!!)
        assertEquals(listOf("new", "differs", "problem"), whole<ReadIn>(31).rows.map { it.state })
    }

    @Test fun provider() = assertTrue(whole<Provider>(28).name.isNotBlank())
}
