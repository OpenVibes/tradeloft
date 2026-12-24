package com.openvibes.tradeloft

import com.openvibes.tradeloft.data.Activities
import com.openvibes.tradeloft.data.Alerts
import com.openvibes.tradeloft.data.Api
import com.openvibes.tradeloft.data.AuthState
import com.openvibes.tradeloft.data.Chart
import com.openvibes.tradeloft.data.Collections
import com.openvibes.tradeloft.data.Compared
import com.openvibes.tradeloft.data.Comparisons
import com.openvibes.tradeloft.data.Decisions
import com.openvibes.tradeloft.data.Duck
import com.openvibes.tradeloft.data.Found
import com.openvibes.tradeloft.data.Guide
import com.openvibes.tradeloft.data.Horizons
import com.openvibes.tradeloft.data.ListPage
import com.openvibes.tradeloft.data.LoftJson
import com.openvibes.tradeloft.data.Market
import com.openvibes.tradeloft.data.Me
import com.openvibes.tradeloft.data.OldPage
import com.openvibes.tradeloft.data.OneCollection
import com.openvibes.tradeloft.data.OneComparison
import com.openvibes.tradeloft.data.OnePage
import com.openvibes.tradeloft.data.OneTask
import com.openvibes.tradeloft.data.Pages
import com.openvibes.tradeloft.data.PickRecord
import com.openvibes.tradeloft.data.Picks
import com.openvibes.tradeloft.data.Plan
import com.openvibes.tradeloft.data.Providers
import com.openvibes.tradeloft.data.Quotes
import com.openvibes.tradeloft.data.Session
import com.openvibes.tradeloft.data.Status
import com.openvibes.tradeloft.data.StockLists
import com.openvibes.tradeloft.data.StockPage
import com.openvibes.tradeloft.data.Story
import com.openvibes.tradeloft.data.Tasks
import com.openvibes.tradeloft.data.Today
import com.openvibes.tradeloft.data.Watches
import com.openvibes.tradeloft.logic.Words
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.decodeFromJsonElement
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Whole answers of the demo server: every endpoint the app reads. */
class SamplesTest {
    @Test fun account() {
        assertFalse(sample<AuthState>("auth_state").needsOwner)
        assertTrue(sample<Session>("login").token.startsWith("tls_"))
        assertEquals("you@example.com", sample<Me>("me").user.email)
        assertTrue(sample<Status>("status").demo)
    }

    @Test fun `an error is a sentence`() {
        assertEquals("Not Found", Api.problem(404, resource("samples/error.json")))
        assertEquals("The server answered 502.", Api.problem(502, "<html>"))
    }

    @Test fun today() {
        val t = sample<Today>("today")
        assertTrue(t.tape.isNotEmpty() && t.moved.all { it.text.isNotBlank() })
        assertTrue(t.quiet <= t.following)
        assertTrue(t.drafts.all { it.slug.isNotBlank() } && t.slipping.all { it.text.isNotBlank() })
    }

    @Test fun market() {
        val m = sample<Market>("market")
        assertEquals("today", m.`when`)
        assertTrue(m.sectors.isNotEmpty() && m.movers.up.isNotEmpty() && m.ripple.myths.isNotEmpty())
        assertTrue(m.drivers.flatMap { it.links }.all { it.name.isNotBlank() })
    }

    @Test fun search() = assertTrue(sample<Found>("search").stocks.isNotEmpty())

    @Test fun stock() {
        val s = sample<StockPage>("stock")
        assertEquals(Words.horizons, s.view!!.horizons.map { it.h })
        assertEquals(7, s.trend.checks.size)
        assertTrue(s.company.years.isNotEmpty() && s.company.quarters.isNotEmpty() && s.ducks.isNotEmpty() && s.news.isNotEmpty())
        assertEquals(2, sample<Horizons>("what_if").horizons.size)
        assertTrue(sample<StockPage>("stock_driver").whyItMatters.isNotEmpty())
    }

    @Test fun charts() {
        val c = sample<Chart>("chart")
        assertEquals(c.bars.size, c.days.size)
        assertTrue(c.closes.all { it.isFinite() })
        assertTrue(c.strip.all { it.size == 2 })
        assertTrue(sample<Chart>("chart_day").points.size > 1)
    }

    @Test fun plan() {
        val p = sample<Plan>("plan")
        assertTrue(p.stop < p.trigger && p.capital > 0)
        assertNotNull(p.odds?.targetFirst)
    }

    @Test fun quotes() = assertTrue(sample<Quotes>("quotes").quotes.values.any { it != null })

    @Test fun compare() {
        val d = sample<Compared>("compare")
        assertEquals(d.ids.toSet(), d.lines.series.keys)
        assertTrue(d.items.all { it.horizons.size == 6 })
        assertTrue(sample<Comparisons>("comparisons").comparisons.isNotEmpty())
        val saved = sample<OneComparison>("comparison").comparison
        assertNotNull(saved.live)
        assertTrue(saved.cells.all { c -> saved.stocks.any { it.id == c.id } })
    }

    @Test fun picks() {
        listOf("picks", "picks_year").map { sample<Picks>(it) }.forEach { p ->
            assertTrue(p.picks.size <= 3)
            assertTrue(p.picks.all { it.why.isNotEmpty() && it.against.isNotEmpty() && it.wrongIf.isNotEmpty() })
            assertEquals(p.gates.map { it.second }.sortedDescending(), p.gates.map { it.second })
        }
        val r = sample<PickRecord>("record")
        assertTrue(r.items.isNotEmpty() && r.finished <= r.made)
    }

    @Test fun lists() {
        assertTrue(sample<StockLists>("lists").lists.isNotEmpty())
        val l = sample<ListPage>("list")
        assertTrue(l.items.isNotEmpty() && l.items.all { it.spark.isNotEmpty() })
        assertEquals("today", l.`when`)
    }

    @Test fun `watches say what they wait for`() {
        val all = sample<Watches>("watches").watches
        assertTrue(all.isNotEmpty() && all.all { Words.rule(it).isNotBlank() })
        assertTrue(sample<Guide>("guide").watchKinds.values.all { it.every >= 1 && it.name.isNotBlank() })
    }

    @Test fun alerts() {
        val a = sample<Alerts>("alerts")
        assertEquals(a.newest, a.alerts.maxOf { it.n })
        assertEquals(a.unread, a.alerts.count { !it.read })
    }

    @Test fun research() {
        assertTrue(sample<Pages>("pages").pages.isNotEmpty())
        val p = sample<OnePage>("page").page
        assertTrue(p.body.contains("{{chart") && p.facts.isNotEmpty() && p.versions.isNotEmpty())
        assertTrue(sample<OldPage>("version").body.isNotBlank())
        assertTrue(sample<Collections>("collections").collections.isNotEmpty())
        assertTrue(sample<OneCollection>("collection").collection.pages.isNotEmpty())
        assertTrue(sample<Map<String, List<Duck>>>("ducks").getValue("ducks").isNotEmpty())
        assertTrue(sample<Decisions>("decisions").decisions.all { it.sure in 50..99 })
        assertTrue(sample<Activities>("activity").activity.isNotEmpty())
    }

    @Test fun news() {
        val stories = LoftJson.decodeFromString<JsonObject>(resource("samples/news.json")).getValue("news")
        assertTrue(LoftJson.decodeFromJsonElement<List<Story>>(stories).all { it.title.isNotBlank() })
    }

    @Test fun tasks() {
        assertTrue(sample<Tasks>("tasks").tasks.any { it.isOpen })
        assertFalse(sample<OneTask>("task").task.isOpen)
        assertTrue(sample<Providers>("providers").providers.all { it.state.isNotBlank() })
    }
}
