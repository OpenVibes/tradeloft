package com.openvibes.tradeloft.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Horizon
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.Ripple
import com.openvibes.tradeloft.data.StockPage
import com.openvibes.tradeloft.data.StockRef
import com.openvibes.tradeloft.data.Trend
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus

@Composable
fun StockScreen(model: Model, id: String) {
    val page = loadKept(model, id, on = setOf("close", "page", "portfolio")) { it.stock(id) }
    var following by remember { mutableStateOf(false) }
    val s = page.value
    Column {
        Header(s?.instrument?.let(Words::label) ?: id.substringAfter(':'), model::back) {
            if (s != null) IconBtn(if (s.onLists.isEmpty()) Icons.Add else Icons.Check, if (s.onLists.isEmpty()) "Follow" else "Following, change lists", { following = true })
        }
        Pull(page) {
            ScrollPage {
                CopyLine(page)
                Waiting(page)
                if (s != null) StockBody(model, s)
            }
        }
    }
    if (following && s != null) FollowSheet(model, s) { following = false }
}

@Composable
private fun ColumnScope.StockBody(model: Model, s: StockPage) {
    val x = s.instrument
    var own by remember(x.id) { mutableStateOf<List<Horizon>?>(null) }
    KeepCurrent(model, remember(s) { listOf(x.id) + s.peers.map { it.id } })
    Top(model, s)
    var writing by remember { mutableStateOf<String?>(null) }
    s.holding?.let { h -> HoldingPart(model, h) { writing = it } }
    Actions(model, s) { writing = "have" }
    writing?.let { kind ->
        val close = { writing = null }
        if (kind == "past") TradesSheet(model, x, close) else OwnSheet(model, x, s.holding, kind, close)
    }
    ChartPart(model, s)
    TrendPart(s.trend)

    val view = s.view
    if (view != null) {
        SectionTitle(if (Loft.simple) "Six horizons" else "Six horizons, one curve")
        Hint(if (Loft.simple) "Tap one for its reasons." else "Higher is better than a typical stock. Tap a point for its reasons.", Modifier.padding(bottom = 4.dp))
        BattenView(own?.let { view.horizons.take(4) + it } ?: view.horizons, x.market, s.ducks)
        view.horizons.firstOrNull { it.h == "5Y" }?.case?.let { NeedsPart(model, x, view.horizons.takeLast(2), s.company) { changed -> own = changed } }
    } else {
        Hint("There isn't enough price history yet to say anything about the six horizons.", Modifier.padding(top = 20.dp))
    }
    BusinessPart(x, s.company, view?.health.orEmpty())
    DucksPart(model, x, s.ducks)
    if (x.canPlan) {
        SectionTitle("If you were to trade it")
        Hint("Entry, stop and size by your own rules. Arithmetic, not advice.", Modifier.padding(bottom = 10.dp))
        Btn("Work out a plan", { model.open(Place.Plan(x.id)) }, Modifier.fillMaxWidth())
    }
    DecisionsPart(model, x, s.decisions)

    SectionTitle("News and filings")
    if (s.news.isEmpty()) Hint("Nothing stored about it yet.")
    s.news.take(8).forEach { StoryRow(model, it, not = x.id) }

    Outside(model, s)

    if (s.next.isNotEmpty()) {
        SectionTitle("Dates")
        s.next.forEach { Fact(it.title, Times.ahead(it.d)) }
    }
    if (s.pages.isNotEmpty()) {
        SectionTitle("Written about it")
        s.pages.forEach { PageRow(model, it) }
    }
    if (s.peers.isNotEmpty()) {
        SectionTitle("Its neighbours")
        s.peers.forEach { p ->
            val peer = Instrument(p.id, p.symbol, p.name, currency = p.currency)
            OpenRow(p.name, Words.trend(p.trend), { model.open(Place.Stock(p.id)) }) {
                Column(horizontalAlignment = Alignment.End, modifier = Modifier.padding(start = 10.dp)) {
                    PriceText(model, peer, p.quote, Type.strong)
                    ChangeText(model, p.id, p.quote)
                }
            }
            Line()
        }
        TextLink("Compare it with these", { model.open(Place.Compare((listOf(x.id) + s.peers.map { it.id }).distinct().take(MOST_COMPARED))) })
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Top(model: Model, s: StockPage) {
    val x = s.instrument
    val quote = model.quote(x.id, s.quote)
    Text(x.name.ifBlank { x.symbol }, style = Type.title, modifier = Modifier.semantics { heading() })
    Hint(listOf(x.id.replace(":", " "), x.sector, x.unit).filter { it.isNotBlank() }.joinToString(", "))
    FlowRow(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.Center) {
        PriceText(model, x, s.quote, Type.bigPrice)
        Row(Modifier.align(Alignment.CenterVertically)) { ChangeText(model, x.id, s.quote, Type.price, 2) }
    }
    Hint(Words.priceLine(quote))
    if (s.trend.state != "none") {
        TrendWord(s.trend.state, s.trend.word, s.trend.since?.let { " since ${Times.day(it)}" }.orEmpty(), Type.body, Modifier.padding(top = 8.dp))
    }
    s.notice?.let { Banner(it.text, if (it.level == "watch") Loft.down else Loft.look) }
    if (s.explain.text.isNotBlank()) Text(realMinus(s.explain.text), style = Type.body, modifier = Modifier.padding(top = 10.dp))
    val stories = s.explain.stories.take(2)
    if (stories.isNotEmpty()) {
        val browse = rememberBrowser(model)
        Hint("In the same hours, which isn't proof:", Modifier.padding(top = 6.dp))
        stories.forEach { TextLink(it.title, { browse(it.url) }) }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Actions(model: Model, s: StockPage, own: () -> Unit) {
    val x = s.instrument
    var watching by remember { mutableStateOf(false) }
    var comparing by remember { mutableStateOf(false) }
    FlowRow(Modifier.fillMaxWidth().padding(top = 14.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Btn("Ask an agent", { model.open(Place.Ask(listOf(StockRef(x.id, x.symbol, x.name)))) }, look = Look.Main)
        Btn("Watch this", { watching = true })
        Btn("Compare with", { comparing = true })
        if (s.holding == null && x.kind in setOf("stock", "etf", "crypto")) Btn("I own this", own)
    }
    if (watching) WatchSheet(model, listOf(StockRef(x.id, x.symbol, x.name))) { watching = false }
    if (comparing) StockPicker(model, "Compare ${Words.label(x)} with", { comparing = false }) { if (it.id != x.id) model.open(Place.Compare(listOf(x.id, it.id))) }
}

private val spans = listOf("1D", "1M", "6M", "1Y", "5Y", "10Y")

@Composable
private fun ChartPart(model: Model, s: StockPage) {
    val x = s.instrument
    var span by remember { mutableStateOf(model.app.store.span.takeIf { it in spans } ?: "1Y") }
    val chart = loadKept(model, x.id, span, on = setOf("close")) { it.chart(x.id, span) }
    SectionTitle("Price")
    Segmented(spans.map { it to it }, span, {
        span = it
        model.app.store.span = it
    }, Modifier.fillMaxWidth().padding(bottom = 10.dp))
    Panel(color = Loft.chart, pad = 12.dp) {
        val shown = chart.value
        if (shown != null) PriceChart(x, shown, model.quote(x.id, s.quote)?.takeIf { it.source != "daily" }?.price)
        else Column(Modifier.padding(vertical = 60.dp)) { Waiting(chart) }
        CopyLine(chart, "Chart from")
    }
}

@Composable
private fun TrendPart(t: Trend) {
    if (t.checks.isEmpty()) return
    SectionTitle("Seven checks on the trend")
    Hint("${t.pointUp} point up, ${t.against} down. Five of seven, held for two days, turn it.")
    t.early?.text?.takeIf { it.isNotBlank() }?.let { Text(realMinus(it), style = Type.small, modifier = Modifier.padding(top = 6.dp)) }
    Panel(Modifier.padding(top = 10.dp)) {
        t.checks.forEachIndexed { i, c ->
            Column(Modifier.padding(top = if (i == 0) 0.dp else 10.dp)) {
                Reason(c.name, c.way)
                if (c.text.isNotBlank()) Hint(realMinus(c.text), Modifier.padding(start = 16.dp))
            }
        }
    }
    if (t.note.isNotBlank()) Hint(t.note, Modifier.padding(top = 6.dp))
}

@Composable
private fun Outside(model: Model, s: StockPage) {
    if (s.ripple.isNotEmpty()) {
        SectionTitle("What moves it from outside")
        s.ripple.forEach { r ->
            Column(Modifier.fillMaxWidth().clickable { model.open(Place.Stock(r.driver)) }.padding(vertical = 10.dp)) {
                Text("${r.name} moved ${Money.pct(r.weekPct)} this week", style = Type.strong)
                Text(usual(r, "it"), style = Type.small, modifier = Modifier.padding(top = 2.dp))
                Hint(r.why, Modifier.padding(top = 2.dp))
            }
            Line()
        }
    }
    if (s.whyItMatters.isNotEmpty()) {
        SectionTitle("Whom it moves")
        s.whyItMatters.forEach { r ->
            Column(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
                Text(r.name, style = Type.strong)
                Text(usual(r, "them"), style = Type.small, modifier = Modifier.padding(top = 2.dp))
                Hint(r.why, Modifier.padding(top = 2.dp))
            }
            Line()
        }
    }
}

private fun usual(r: Ripple, whom: String): String {
    val later = if (r.lag > 0) ", ${Words.plural(r.lag, "week")} later" else ""
    return if (r.usualPct == null) "Not enough weeks to say what that does." else "A week like this usually moves $whom ${Money.pct(r.usualPct)}$later."
}

/** Which lists it is on. A tap puts it on or takes it off. */
@Composable
private fun FollowSheet(model: Model, s: StockPage, close: () -> Unit) {
    val lists = loadKept(model, on = setOf("follow")) { it.lists() }
    val x = s.instrument
    Sheet("Follow ${Words.label(x)}", close) {
        Waiting(lists)
        Column {
            lists.value?.lists.orEmpty().forEach { l ->
                val on = l.id in s.onLists
                Tick(on, l.name, {
                    close()
                    if (on) model.actWithUndo("Off ${l.name}") { it.unfollow(x.id, l.id) } else model.act("On ${l.name}") { it.follow(x.id, l.id) }
                })
            }
        }
    }
}
