@file:OptIn(ExperimentalFoundationApi::class, ExperimentalLayoutApi::class)

package com.openvibes.tradeloft.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Holding
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.OwnBrief
import com.openvibes.tradeloft.data.OwnHistory
import com.openvibes.tradeloft.data.OwnTotal
import com.openvibes.tradeloft.data.Portfolio
import com.openvibes.tradeloft.data.StockRef
import com.openvibes.tradeloft.data.Weight
import com.openvibes.tradeloft.logic.ChartMath
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Own
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import java.time.LocalDate

private const val PROMPT = "Look through my portfolio. For each holding: what changed this week, and does it matter? Where is my money concentrated? " +
    "Give the strongest case against the three largest, with sources. No advice to buy or sell."

/** What is open over the page. */
private sealed interface Doing {
    data object Find : Doing
    data object FindCoin : Doing
    data class Write(val x: Instrument, val kind: String) : Doing
    data object Bring : Doing
    data class Past(val x: Instrument?) : Doing
    data class About(val h: Holding) : Doing
    data object More : Doing
    data class Watch(val kind: String) : Doing
}

/** What is owned: written down by the person or their agents, added up by the server. Nothing here reaches a broker. */
@Composable
fun PortfolioScreen(model: Model) {
    var part by remember { mutableStateOf(model.app.store.ownPart.takeIf { p -> Own.parts.any { it.first == p } } ?: "all") }
    val got = loadKept(model, part, on = setOf("portfolio", "close")) { it.portfolio(part) }
    val history = loadKept(model, part, on = setOf("portfolio", "close")) { it.portfolioHistory(part) }
    val turn = { to: String ->
        part = to
        model.app.store.ownPart = to
    }
    LaunchedEffect(got.value) { // The last coin was taken off while only coins were shown.
        val has = got.value?.has.orEmpty()
        if (part != "all" && has.isNotEmpty() && has[part] == 0) turn("all")
    }
    var doing by remember { mutableStateOf<Doing?>(null) }
    val read = got.value
    val p = read?.let { Own.at(it) { h -> model.quote(h.id, h.quote) } }
    KeepCurrent(model, remember(read) { read?.holdings.orEmpty().map { it.id } })
    Column {
        Header("Portfolio") {
            if (p != null) {
                IconBtn(Icons.Add, if (part == "crypto") "Add crypto" else "Add a holding", { doing = if (part == "crypto") Doing.FindCoin else Doing.Find })
                IconBtn(Icons.More, "More", { doing = Doing.More })
            }
        }
        Pull(got) {
            ScrollPage {
                CopyLine(got)
                Waiting(got)
                if (p != null) {
                    if (p.holdings.isEmpty() && p.sold.isEmpty()) Start { doing = it } else Body(model, p, part, turn, history.value) { doing = it }
                }
            }
        }
    }
    val close = { doing = null }
    val holdings = p?.holdings.orEmpty()
    when (val now = doing) {
        null -> {}
        Doing.FindCoin -> CoinPicker(model, close) { x -> doing = Doing.Write(x, if (holdings.any { it.id == x.id }) "buy" else "have") }
        Doing.Find -> StockPicker(model, "Which stock, fund or coin?", close) { x -> doing = Doing.Write(x, if (holdings.any { it.id == x.id }) "buy" else "have") }
        is Doing.Write -> OwnSheet(model, now.x, holdings.firstOrNull { it.id == now.x.id }, now.kind, close)
        Doing.Bring -> BringSheet(model, close)
        is Doing.Past -> TradesSheet(model, now.x, close)
        is Doing.Watch -> WatchSheet(model, emptyList(), owned = true, start = now.kind, prompt = if (now.kind == "agent") PROMPT else "", every = if (now.kind == "agent") 10080 else null, close = close)
        is Doing.About -> HoldingMenu(model, now.h, close) { doing = it }
        Doing.More -> Sheet("Portfolio", close) {
            val stocks = holdings.filter { !it.coin }
            Column {
                MenuRow("Bring in a broker's file") { doing = Doing.Bring }
                if (holdings.isNotEmpty() || p?.sold?.isNotEmpty() == true) MenuRow("All trades") { doing = Doing.Past(null) }
                if (holdings.isNotEmpty()) {
                    MenuRow("Have an agent look every week") { doing = Doing.Watch("agent") }
                    MenuRow("Watch everything I own") { doing = Doing.Watch("trend") }
                }
                if (stocks.size > 1) {
                    MenuRow("Compare the largest") {
                        close()
                        model.open(Place.Compare(Own.sorted(stocks, "size").take(MOST_COMPARED).map { it.id }))
                    }
                }
            }
        }
    }
}

@Composable
private fun ColumnScope.Start(open: (Doing) -> Unit) {
    Empty(
        "Write down what you own",
        "Tradeloft then follows every one of them, adds up what they are worth, and sets them against the same money in NIFTY.",
    ) { Btn("Add a holding", { open(Doing.Find) }, look = Look.Main) }
    Btn("Add crypto", { open(Doing.FindCoin) }, Modifier.fillMaxWidth().padding(bottom = 8.dp))
    Btn("Bring in a broker's file", { open(Doing.Bring) }, Modifier.fillMaxWidth())
    Hint("Or tell an agent that has your key: “I own 25 HAL at 4,200. Put it in Tradeloft.”", Modifier.padding(top = 14.dp))
    Hint("It stays on your server. Tradeloft keeps the record; it can't place an order.", Modifier.padding(top = 10.dp))
}

@Composable
private fun HoldingMenu(model: Model, h: Holding, close: () -> Unit, open: (Doing) -> Unit) {
    val x = h.instrument
    Sheet(h.name.ifBlank { h.symbol }, close) {
        Column {
            MenuRow("I bought more") { open(Doing.Write(x, "buy")) }
            MenuRow("I sold some") { open(Doing.Write(x, "sell")) }
            MenuRow("Its trades") { open(Doing.Past(x)) }
            MenuRow(if (h.coin) "Correct amount and cost" else "Correct shares and average") { open(Doing.Write(x, "have")) }
            MenuRow("Ask an agent about it") { close(); model.open(Place.Ask(listOf(StockRef(h.id, h.symbol, h.name)))) }
            MenuRow("Take it off", look = Look.Danger) {
                close()
                model.askThen("Take ${h.name} off?", "Its trades go with it. You can undo it.", "Take it off") { model.actWithUndo("${Words.label(x)} taken off") { it.disown(h.id) } }
            }
        }
    }
}

@Composable
private fun ColumnScope.Body(model: Model, p: Portfolio, part: String, turn: (String) -> Unit, history: OwnHistory?, open: (Doing) -> Unit) {
    val t = p.total
    val crypto = part == "crypto"
    if (Own.parts.drop(1).all { (p.has[it.first] ?: 0) > 0 }) Segmented(Own.parts, part, turn, Modifier.fillMaxWidth().padding(bottom = 14.dp))
    Text(Money.money(t.value, t.currency, 0), style = Type.bigPrice, modifier = Modifier.semantics { contentDescription = "Worth ${Money.money(t.value, t.currency, 0)}" })
    if (t.day != null) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("${Own.gain(t.day, t.currency)}, ${Money.pct(t.dayPct, 2)}", style = Type.price, color = Loft.way(t.day, 0.5))
            Hint(p.`when`, Modifier.padding(start = 8.dp))
        }
    }
    Hint(listOfNotNull(Words.plural(p.holdings.size, if (crypto) "coin" else "holding"), p.rate?.let { "dollars at ${Money.money(it, "INR")}" }, "only on your server").joinToString(", "), Modifier.padding(top = 2.dp))
    FlowRow(Modifier.fillMaxWidth().padding(top = 14.dp, bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (!crypto) Btn("Add a holding", { open(Doing.Find) }, look = Look.Main)
        Btn("Add crypto", { open(Doing.FindCoin) }, look = if (crypto) Look.Main else Look.Plain)
        Btn("Ask an agent", { model.open(Place.Ask(Own.sorted(p.holdings, "size").take(40).map { StockRef(it.id, it.symbol, it.name) }, PROMPT)) })
    }
    Fact("You paid", Money.money(t.invested, t.currency, 0))
    GainFact(if (t.gain < 0) "Down on that" else "Up on that", t.gain, t.gainPct, t.currency)
    if (t.dividends > 0) Fact("Dividends since you bought", Money.money(t.dividends, t.currency, 0))
    if (p.sold.isNotEmpty()) GainFact("Made on what you sold", t.booked, null, t.currency)

    Course(model, history)

    if (p.facts.isNotEmpty()) {
        SectionTitle("What stands out")
        p.facts.forEach { f ->
            val one = f.ids.singleOrNull()
            Text(realMinus(f.text), style = Type.body, modifier = Modifier.fillMaxWidth().then(if (one != null) Modifier.clickable { model.open(Place.Stock(one)) } else Modifier).padding(vertical = 9.dp))
            Line()
        }
    }

    if (p.holdings.isNotEmpty()) {
        var sort by remember { mutableStateOf(model.app.store.ownSort) }
        // The order is the one that was read: rows don't change places while someone reads them.
        val order = remember(p.holdings.map { it.id }, sort) { Own.sorted(p.holdings, sort).map { it.id } }
        val (coins, stocks) = order.mapNotNull { id -> p.holdings.firstOrNull { it.id == id } }.partition { it.coin }
        val rows = @Composable { some: List<Holding> -> some.forEach { h -> HoldingRow(model, h) { open(Doing.About(h)) } } }
        SectionTitle(if (stocks.isEmpty()) "Crypto" else if (coins.isEmpty()) "Holdings" else "Stocks and funds")
        Choice("Sort", Own.sorts, sort, {
            sort = it
            model.app.store.ownSort = it
        }, Modifier.padding(bottom = 6.dp))
        p.parts["stocks"]?.let { PartLine(it) }
        rows(stocks)
        if (coins.isNotEmpty()) {
            if (stocks.isNotEmpty()) SectionTitle("Crypto")
            p.parts["crypto"]?.let { PartLine(it) }
            rows(coins)
            Hint("Coins are priced in dollars on world markets and turned into your currency at today's rate, so your exchange may show a little more or less.", Modifier.padding(top = 10.dp))
        }
    }

    if (!crypto && (p.sectors.size > 1 || p.currencies.size > 1)) {
        SectionTitle("By sector")
        Weights(p.sectors)
        if (p.currencies.size > 1) {
            Hint(p.currencies.joinToString(", ") { "${Money.num(it.weight, 0)}% in ${when (it.currency) { "USD" -> "dollars"; "INR" -> "rupees"; else -> it.currency }}" }, Modifier.padding(top = 8.dp))
        }
    }

    if (p.sold.isNotEmpty()) {
        SectionTitle("What you sold")
        p.sold.forEach { s ->
            val coin = s.kind == "crypto"
            OpenRow(if (coin) s.name else s.symbol.ifBlank { s.name }, "${Own.count(s.quantity, s.kind)}${if (coin) " ${s.symbol}" else if (s.all) "" else " of them"}, last on ${Times.day(s.last)}", { model.open(Place.Stock(s.id)) }) {
                Text(Own.gain(s.gain, s.gainPct, s.currency), style = Type.label, color = Loft.way(s.gain, 0.5), modifier = Modifier.padding(start = 10.dp))
            }
            Line()
        }
    }

    val news = load(model, part, on = setOf("news", "portfolio")) { it.newsOnWhatIsOwned(part) }
    val stories = news.value.orEmpty()
    if (stories.isNotEmpty()) {
        SectionTitle("News on what you own")
        stories.forEach { StoryRow(model, it) }
    }
}

/** What one part comes to, when both are shown. */
@Composable
private fun PartLine(t: OwnTotal) {
    Row(Modifier.fillMaxWidth().semantics(mergeDescendants = true) {}.padding(bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(Own.sumOf(t.value, t.currency), style = Type.strong)
        Text(Own.gain(t.gain, t.gainPct, t.currency), style = Type.label, color = Loft.way(t.gain, Own.none(t.currency)), modifier = Modifier.padding(start = 10.dp))
    }
}

@Composable
private fun GainFact(label: String, gain: Double, pct: Double?, currency: String) {
    Row(Modifier.fillMaxWidth().semantics(mergeDescendants = true) {}.padding(vertical = 7.dp)) {
        Text(label, style = Type.body, color = Loft.quiet, modifier = Modifier.weight(1f).padding(end = 12.dp))
        Text(Own.gain(gain, pct, currency), style = Type.strong, color = Loft.way(gain, 0.5))
    }
}

@Composable
private fun HoldingRow(model: Model, h: Holding, more: () -> Unit) {
    val x = h.instrument
    Row(
        Modifier.fillMaxWidth().combinedClickable(onLongClickLabel = "Change", onLongClick = more) { model.open(Place.Stock(h.id)) }.padding(top = 11.dp, bottom = 11.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(Words.label(x), style = Type.name, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Hint(if (h.coin) "${Own.coins(h.quantity)} ${h.symbol} for ${Own.given(h.paid)}" else "${Own.count(h.quantity)} at ${Money.price(h.average, h.currency)}")
            h.trend?.takeIf { it.state != "none" }?.let { TrendWord(it.state, it.word, modifier = Modifier.padding(top = 4.dp)) }
        }
        Column(Modifier.padding(start = 10.dp), horizontalAlignment = Alignment.End) {
            Text(if (h.value == null) "no price yet" else Own.sumOf(h.value, h.currency), style = Type.price)
            Text(Own.gain(h.gain, h.gainPct, h.currency), style = Type.label, color = Loft.way(h.gain, Own.none(h.currency)))
            Change(h.quote?.pct, Type.small, after = " today")
        }
        IconBtn(Icons.More, "Change ${Words.label(x)}", more, Loft.quiet)
    }
    Line()
}

/** Shares of the whole as bars, longest first. */
@Composable
private fun Weights(rows: List<Weight>) {
    val most = rows.maxOfOrNull { it.weight }?.coerceAtLeast(1.0) ?: return
    rows.forEach { w ->
        Column(Modifier.fillMaxWidth().semantics(mergeDescendants = true) {}.padding(vertical = 6.dp)) {
            Row {
                Text(w.name.ifBlank { "No sector" }, style = Type.small, modifier = Modifier.weight(1f).padding(end = 10.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("${Money.num(w.weight, 0)}%", style = Type.label)
            }
            Box(Modifier.padding(top = 4.dp).fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)).background(Loft.deep)) {
                Box(Modifier.fillMaxHeight().fillMaxWidth((w.weight / most).toFloat().coerceIn(0.01f, 1f)).background(Loft.recovering, RoundedCornerShape(3.dp)))
            }
        }
    }
}

private val spans = listOf("1M" to 31L, "6M" to 183L, "1Y" to 366L, "All" to 36_500L)

/** One day of the line: what it was worth, what was paid, and the same money in the index. */
private class Worth(val day: String, val worth: Double?, val paid: Double?, val index: Double?)

@Composable
private fun Course(model: Model, history: OwnHistory?) {
    if (history == null) return
    var span by remember { mutableStateOf(model.app.store.ownSpan.takeIf { s -> spans.any { it.first == s } } ?: "All") }
    val all = remember(history) {
        fun n(e: kotlinx.serialization.json.JsonElement?) = (e as? JsonPrimitive)?.doubleOrNull
        history.points.map { Worth((it.getOrNull(0) as? JsonPrimitive)?.contentOrNull.orEmpty(), n(it.getOrNull(1)), n(it.getOrNull(2)), n(it.getOrNull(3))) }
    }
    SectionTitle("What it was worth")
    if (all.size < 2) return Hint("The line starts with the first full day after you write something down.")
    Segmented(spans.map { it.first to it.first }, span, {
        span = it
        model.app.store.ownSpan = it
    }, Modifier.fillMaxWidth().padding(bottom = 10.dp))
    val from = LocalDate.now().minusDays(spans.first { it.first == span }.second).toString()
    val points = remember(all, span) { all.filter { it.day >= from }.takeIf { it.size >= 2 } ?: all.takeLast(2) }
    Panel(color = Loft.chart, pad = 12.dp) { MoneyChart(points, history.currency, history.market.ifBlank { "the index" }) }
}

@Composable
private fun MoneyChart(points: List<Worth>, currency: String, market: String) {
    var place by remember(points) { mutableStateOf<Float?>(null) }
    val measure = rememberTextMeasurer()
    val share = remember { PlotShare() }
    val index = place?.let { ChartMath.indexAt(it, share.value, points.size) }
    fun say(w: Worth) = "${Money.money(w.worth, currency, 0)}, paid ${Money.money(w.paid, currency, 0)}. The same money in $market: ${Money.money(w.index, currency, 0)}"
    Reading(if (index != null) "${Times.dayWithYear(points[index].day)}: ${say(points[index])}" else "Now: ${say(points.last())}")
    val values = points.flatMap { listOfNotNull(it.worth, it.paid, it.index) }
    if (values.isEmpty()) return
    val low = values.min()
    val high = values.max()
    val spoken = "From ${Times.dayWithYear(points.first().day)} to ${Times.dayWithYear(points.last().day)}. Now ${say(points.last())}."
    Canvas(Modifier.fillMaxWidth().height(220.dp).semantics { contentDescription = spoken }.readAcross { place = it }) {
        val top = 8.dp.toPx()
        val bottom = size.height - 26.dp.toPx()
        val span = (high - low).takeIf { it > 0 } ?: 1.0
        val y = { v: Double -> bottom - ((v - low) / span).toFloat() * (bottom - top) }
        val plot = grid(measure, ChartMath.ticks(low, high), { short(it, currency) }, y)
        share.value = plot / size.width
        val at = { i: Int -> plot * i / (points.size - 1) }
        line(points.map { it.paid }, Loft.quiet, 1.5.dp.toPx(), at, y, dashes())
        line(points.map { it.index }, Loft.recovering, 2.dp.toPx(), at, y)
        line(points.map { it.worth }, Loft.chalk, 2.dp.toPx(), at, y)
        val first = measure.measure(Times.dayWithYear(points.first().day), Type.tiny)
        val last = measure.measure(Times.dayWithYear(points.last().day), Type.tiny)
        drawText(first, Loft.quiet, Offset(0f, size.height - first.size.height))
        drawText(last, Loft.quiet, Offset(plot - last.size.width, size.height - last.size.height))
        points.lastOrNull()?.worth?.let { drawCircle(Loft.chalk, 3.5.dp.toPx(), Offset(at(points.lastIndex), y(it))) }
        if (index != null) {
            drawLine(Loft.chalk, Offset(at(index), top), Offset(at(index), bottom), 1.dp.toPx())
            points[index].index?.let { drawCircle(Loft.recovering, 4.dp.toPx(), Offset(at(index), y(it))) }
            points[index].worth?.let { drawCircle(Loft.chalk, 5.dp.toPx(), Offset(at(index), y(it))) }
        }
    }
    FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        KeyItem("Worth") { drawLine(Loft.chalk, Offset(0f, center.y), Offset(size.width, center.y), 2.5.dp.toPx()) }
        KeyItem("What you paid") { drawLine(Loft.quiet, Offset(0f, center.y), Offset(size.width, center.y), 1.5.dp.toPx(), pathEffect = dashes()) }
        KeyItem("The same money in $market") { drawLine(Loft.recovering, Offset(0f, center.y), Offset(size.width, center.y), 2.5.dp.toPx()) }
    }
}

/** For the edge of a chart: "₹8.7 lakh", "$12k". */
private fun short(v: Double, currency: String): String = when {
    currency == "INR" && v >= 1e7 -> Money.money(v / 1e7, currency, 1) + " cr"
    currency == "INR" && v >= 1e5 -> Money.money(v / 1e5, currency, 1) + " lakh"
    v >= 1e6 -> Money.money(v / 1e6, currency, 1) + "m"
    v >= 1e4 && currency != "INR" -> Money.money(v / 1e3, currency, 0) + "k"
    else -> Money.money(v, currency, 0)
}

/** On a stock's own page: how much of it is owned and how that went. */
@Composable
fun HoldingPart(model: Model, h: Holding, open: (String) -> Unit) {
    val quote = model.quote(h.id, h.quote)
    Panel(Modifier.padding(top = 14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("You own ${Own.count(h.quantity, h.kind)}${if (h.coin) " ${h.symbol}" else ""}", style = Type.name)
                Hint((if (h.coin) "for ${Own.given(h.paid)}" else "at ${Money.price(h.average, h.currency)} on average") + (h.since?.let { ", since ${Times.day(it)}" } ?: ""))
            }
            val price = quote?.price
            val worth = if (price != null) price * h.fx * h.quantity else h.value
            val gain = worth?.minus(h.invested)
            Column(horizontalAlignment = Alignment.End, modifier = Modifier.padding(start = 10.dp)) {
                Text(Own.sumOf(worth, h.currency), style = Type.price)
                Text(Own.gain(gain, if (gain != null && h.invested > 0) gain / h.invested * 100 else h.gainPct, h.currency), style = Type.label, color = Loft.way(gain, Own.none(h.currency)))
            }
        }
        h.beside?.let { Hint("The same money in ${it.market} since ${Times.day(it.since)}: ${Money.pct(it.marketPct)}", Modifier.padding(top = 6.dp)) }
        if (h.dividends > 0) Hint("Dividends since you bought: ${Money.money(h.dividends, h.currency, 0)}")
        Row(horizontalArrangement = Arrangement.spacedBy(18.dp)) {
            TextLink("I bought more", { open("buy") })
            TextLink("I sold some", { open("sell") })
            TextLink("Trades", { open("past") })
        }
    }
}

/** On Today: what it is worth, how the day went, and what moved it. */
@Composable
fun OwnCard(model: Model, p: OwnBrief) {
    Panel(Modifier.padding(top = 4.dp, bottom = 18.dp), onClick = { model.show(Tab.Portfolio) }) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Hint("What you own")
                Text(Money.money(p.value, p.currency, 0), style = Type.price)
            }
            if (p.day != null) {
                Column(horizontalAlignment = Alignment.End) {
                    Text("${Own.gain(p.day, p.currency)}, ${Money.pct(p.dayPct, 2)}", style = Type.strong, color = Loft.way(p.day, 0.5))
                    Hint(p.`when`)
                }
            }
        }
        if (p.movers.isNotEmpty()) {
            Row(Modifier.padding(top = 8.dp)) {
                p.movers.take(2).forEach { m ->
                    Text("${m.symbol.ifBlank { m.name }} ", style = Type.small, maxLines = 1)
                    Text(Own.gain(m.day, m.currency), style = Type.label, color = Loft.way(m.day, 0.5), maxLines = 1)
                    Spacer(Modifier.width(16.dp))
                }
            }
        }
    }
}
