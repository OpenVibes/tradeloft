package com.openvibes.tradeloft.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Breadth
import com.openvibes.tradeloft.data.Driver
import com.openvibes.tradeloft.data.Market
import com.openvibes.tradeloft.data.RippleTest
import com.openvibes.tradeloft.data.Sector
import com.openvibes.tradeloft.data.Tile
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus
import kotlin.math.abs
import kotlin.math.roundToInt

@Composable
fun MarketScreen(model: Model) {
    val got = load(model, on = setOf("market", "close")) { it.market() }
    Column {
        Header("The market", model::back)
        Pull(got) {
            ScrollPage {
                CopyLine(got)
                Waiting(got)
                got.value?.let { MarketBody(model, it) }
            }
        }
    }
}

@Composable
private fun MarketBody(model: Model, m: Market) {
    val heading = when (m.regime.label) {
        "Uptrend" -> "The market is rising"
        "Downtrend" -> "The market is falling"
        else -> "The market can't decide"
    }
    Text(heading, style = Type.title)
    if (m.regime.text.isNotBlank()) Text(realMinus(m.regime.text), style = Type.body, modifier = Modifier.padding(top = 4.dp, bottom = 4.dp))
    SessionLine(m.session)
    Tape(model, m.tape)
    m.breadth?.let { Wide(it, m.`when`) }
    Ripples(model, m.drivers, m.ripple)
    Sectors(model, m.sectors, m.`when`)
    Moved(model, "Up most ${m.`when`}", m.movers.up)
    Moved(model, "Down most ${m.`when`}", m.movers.down)
}

private val states = listOf("up", "weakening", "recovering", "down")

/** How many stocks take part: a few big ones can hold an index up alone. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Wide(b: Breadth, on: String) {
    SectionTitle("How wide it is")
    Text("${b.up} rose and ${b.down} fell $on.".replace(" .", "."), style = Type.body)
    b.above200?.let { Hint("$it in 100 stand above their 200-day average.", Modifier.padding(top = 2.dp)) }
    val counts = states.map { it to (b.states[it] ?: 0) }.filter { it.second > 0 }
    val sum = counts.sumOf { it.second }
    if (sum == 0) return
    val shares = counts.map { (s, n) -> s to (n * 100.0 / sum).roundToInt() }
    Row(
        Modifier.fillMaxWidth().padding(vertical = 10.dp).clip(Rounded).semantics { contentDescription = shares.joinToString(", ") { "${Words.trend(it.first)}: ${it.second} percent" } },
        horizontalArrangement = Arrangement.spacedBy(2.dp),
    ) { counts.forEach { (s, n) -> Box(Modifier.weight(n.toFloat()).height(14.dp).background(Loft.trend(s))) } }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(16.dp)) { shares.forEach { (s, n) -> KeyItem("${Words.trend(s)} $n%") { drawRect(Loft.trend(s)) } } }
}

/** What moved abroad this week and what a week like that usually does here. */
@Composable
private fun Ripples(model: Model, drivers: List<Driver>, test: RippleTest) {
    var beliefs by rememberSaveable { mutableStateOf(false) }
    val shown = drivers.map { d -> d.copy(links = d.links.filter { it.direct && abs(it.usualPct ?: 0.0) >= 0.2 }) }.filter { it.links.isNotEmpty() && it.weekPct != null }.take(7)
    SectionTitle("Ripples")
    Hint("What moved abroad this week, and what a week like that usually does here. Only links that held up in a test of ${Words.plural(test.tested, "pair")} are shown.", Modifier.padding(bottom = 10.dp))
    if (shown.isEmpty()) Text("Nothing abroad moved enough this week.", style = Type.body)
    shown.forEach { d ->
        Panel(Modifier.padding(bottom = 8.dp), onClick = { model.open(Place.Stock(d.id)) }) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(d.name, style = Type.name, modifier = Modifier.weight(1f))
                Change(d.weekPct, Type.price)
            }
            d.links.sortedByDescending { abs(it.usualPct ?: 0.0) }.forEach { l ->
                Column(Modifier.fillMaxWidth().padding(top = 9.dp).semantics(mergeDescendants = true) {}) {
                    Row {
                        Text("${l.name} usually" + if (l.lag > 0) ", ${Words.plural(l.lag, "week")} later" else "", style = Type.body, modifier = Modifier.weight(1f).padding(end = 10.dp))
                        Change(l.usualPct, Type.strong)
                    }
                    if (l.why.isNotBlank()) Hint(l.why)
                }
            }
        }
    }
    if (test.myths.isEmpty()) return
    TextLink(if (beliefs) "Hide the beliefs that failed" else "Beliefs that failed the test", { beliefs = !beliefs })
    if (beliefs) {
        test.myths.forEach { m ->
            val how = m.beta?.let { if (it < 0) "Measured the other way in ${test.weeks} weeks" else "Too weak in ${test.weeks} weeks" }
            Column(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
                Text(m.claim, style = Type.body)
                if (how != null) Hint(how)
            }
            Line()
        }
    }
}

@Composable
private fun Sectors(model: Model, sectors: List<Sector>, on: String) {
    if (sectors.isEmpty()) return
    var span by rememberSaveable { mutableStateOf("1M") }
    SectionTitle("Sectors")
    Segmented(listOf("1D" to if (on == "today") "Today" else "Last day", "1W" to "Week", "1M" to "Month", "1Y" to "Year"), span, { span = it }, Modifier.fillMaxWidth().padding(bottom = 8.dp))
    val rows = remember(sectors, span) { sectors.map { it to if (span == "1D") it.quote?.pct else it.past[span] }.sortedByDescending { it.second ?: -1e9 } }
    val most = rows.maxOf { abs(it.second ?: 0.0) }.coerceAtLeast(0.1)
    rows.forEach { (s, v) ->
        Row(Modifier.fillMaxWidth().clickable { model.open(Place.Stock(s.id)) }.defaultMinSize(minHeight = 48.dp).semantics(mergeDescendants = true) {}, verticalAlignment = Alignment.CenterVertically) {
            Text(s.name, style = Type.body, modifier = Modifier.weight(1f))
            // Falls grow to the left of the middle, rises to the right.
            Row(Modifier.width(108.dp), verticalAlignment = Alignment.CenterVertically) {
                val part = (abs(v ?: 0.0) / most).toFloat()
                Box(Modifier.weight(1f), contentAlignment = Alignment.CenterEnd) { if ((v ?: 0.0) < 0) Box(Modifier.fillMaxWidth(part).height(8.dp).background(Loft.down)) }
                Box(Modifier.width(1.dp).height(22.dp).background(Loft.edge))
                Box(Modifier.weight(1f)) { if ((v ?: 0.0) > 0) Box(Modifier.fillMaxWidth(part).height(8.dp).background(Loft.up)) }
            }
            Spacer(Modifier.width(8.dp))
            Box(Modifier.width(78.dp), contentAlignment = Alignment.CenterEnd) { Change(v) }
        }
    }
}

@Composable
private fun Moved(model: Model, title: String, tiles: List<Tile>) {
    if (tiles.isEmpty()) return
    KeepCurrent(model, remember(tiles) { tiles.map { it.id } })
    SectionTitle(title.trim())
    tiles.forEach { t ->
        OpenRow(t.symbol.ifBlank { t.name }, t.name, { model.open(Place.Stock(t.id)) }) {
            Column(horizontalAlignment = Alignment.End) {
                PriceText(model, t.instrument, t.quote, Type.strong)
                ChangeText(model, t.id, t.quote)
            }
        }
        Line()
    }
}
