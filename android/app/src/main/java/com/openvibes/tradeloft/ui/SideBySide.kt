package com.openvibes.tradeloft.ui

import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.openvibes.tradeloft.data.CompareItem
import com.openvibes.tradeloft.data.Compared
import com.openvibes.tradeloft.data.Horizon
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus

private val spans = listOf("6M", "1Y", "3Y", "5Y", "10Y")

/** Everything a comparison works out by itself. [drop] takes a stock out, where that is possible. */
@Composable
fun SideBySide(model: Model, d: Compared, span: String, onSpan: (String) -> Unit, drop: ((String) -> Unit)? = null) {
    KeepCurrent(model, remember(d.ids) { d.items.map { it.id } })
    HorizonTable(model, d, drop)
    Ahead(d)

    SectionTitle("From the same day")
    Segmented(spans.map { it to it }, span, onSpan, Modifier.fillMaxWidth().padding(bottom = 10.dp))
    Panel(color = Loft.chart, pad = 12.dp) { LinesChart(d.lines, d.items.map { it.id to Words.label(it.instrument) }) }

    Figures(d)
    Splits(d)

    if (d.correlation.pairs.isNotEmpty()) {
        SectionTitle("How much they move together")
        val name = d.items.associate { it.id to Words.label(it.instrument) }
        d.correlation.pairs.forEach { p -> Fact("${name[p.a] ?: p.a} and ${name[p.b] ?: p.b}", "${Money.num(p.r, 2)}, ${together(p.r)}") }
        if (d.correlation.note.isNotBlank()) Hint(d.correlation.note, Modifier.padding(top = 4.dp))
    }
}

private fun together(r: Double?): String = when {
    r == null -> "not known"
    r >= 0.7 -> "nearly the same"
    r >= 0.4 -> "often together"
    r >= 0.15 -> "a little"
    r > -0.15 -> "hardly at all"
    else -> "against each other"
}

/** Stocks as rows, the six horizons as columns under their own curve. The best cell of a column has a frame. */
@Composable
fun HorizonTable(model: Model, d: Compared, drop: ((String) -> Unit)? = null) {
    var open by remember { mutableStateOf<Pair<CompareItem, Horizon>?>(null) }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        d.items.forEachIndexed { i, x ->
            Panel(pad = 10.dp) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Row(Modifier.weight(1f).clip(Rounded).clickable { model.open(Place.Stock(x.id)) }.defaultMinSize(minHeight = 48.dp), verticalAlignment = Alignment.CenterVertically) {
                        Dot(Loft.series[i % Loft.series.size])
                        Column(Modifier.padding(start = 9.dp)) {
                            Text(Words.label(x.instrument), style = Type.name, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            TrendWord(x.trend?.state ?: "none", x.trend?.word.orEmpty())
                        }
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        PriceText(model, x.instrument, x.quote, Type.strong)
                        ChangeText(model, x.id, x.quote)
                    }
                    if (drop != null && d.items.size > 2) IconBtn(Icons.Close, "Take ${x.name} out", { drop(x.id) }, Loft.quiet)
                }
                if (x.horizons.isEmpty()) {
                    Hint("Not enough price history for the horizons.")
                } else {
                    SmallBatten(x.horizons, x.market)
                    Row(Modifier.fillMaxWidth()) {
                        x.horizons.forEach { h ->
                            val best = d.best[h.h]?.id == x.id
                            HorizonCell(h, best, Modifier.weight(1f)) { open = x to h }
                        }
                    }
                }
            }
        }
    }
    Hint("Days to a year: odds in 100 of beating a typical stock. 5 and 10 years: the middle case, a year. Tap a number for its reasons.", Modifier.padding(top = 8.dp))
    open?.let { (x, h) -> Sheet(x.name, { open = null }) { HorizonStory(h) } }
}

@Composable
private fun HorizonCell(h: Horizon, best: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val shape = RoundedCornerShape(8.dp)
    Column(
        modifier.padding(horizontal = 2.dp).clip(shape).then(if (best) Modifier.border(1.5.dp, Loft.chalk, shape) else Modifier).clickable(onClickLabel = "Reasons", onClick = onClick)
            .semantics(mergeDescendants = true) { contentDescription = "${Words.horizon(h.h)}: ${h.word}, ${Words.horizonNumber(h)}${if (best) ", clearly ahead" else ""}" }
            .defaultMinSize(minHeight = 48.dp).padding(vertical = 5.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
    ) {
        Text(Words.horizonShort(h.h), style = Type.tiny, color = Loft.quiet, maxLines = 1)
        Text(Words.horizonNumber(h), style = Type.label, maxLines = 1, softWrap = false)
    }
}

/** Who is clearly ahead at each horizon, and why nobody is where the lead is smaller than the noise. */
@Composable
private fun Ahead(d: Compared) {
    if (d.best.isEmpty()) return
    SectionTitle("Clearly ahead")
    Words.horizons.forEach { h ->
        val best = d.best[h] ?: return@forEach
        val who = d.items.firstOrNull { it.id == best.id }?.let { Words.label(it.instrument) }
        Fact("Over ${Words.horizon(h)}", who ?: "Nobody", detail = realMinus(best.why.ifBlank { "Too close to call" }))
    }
}

private class FigureLine(val label: String, val values: List<String>)

private fun figureLines(d: Compared): List<FigureLine> {
    val rows = d.table.map { r -> FigureLine(r.label, d.items.map { Money.figure(r.key, r.values[it.id], r.unit, it.currency) }) }
    fun line(label: String, value: (CompareItem) -> String?) = FigureLine(label, d.items.map { value(it) ?: Money.NONE })
    return rows + listOf(
        line("Business checks passed") { x -> x.health.filter { it.ok != null }.takeIf { it.isNotEmpty() }?.let { known -> "${known.count { it.ok == true }} of ${known.size}" } },
        line("Worst fall in the data") { x -> x.worstFall?.pct?.let { Money.pct(it, 0) } },
        line("A normal year swings") { x -> x.swing?.yearPct?.let { "±${Money.num(it, 0)}%" } },
    )
}

/** The names of the figures stay put; the stocks scroll sideways beside them. */
@Composable
private fun Figures(d: Compared) {
    val rows = remember(d) { figureLines(d) }
    SectionTitle("Figures")
    if (!d.sameCurrency) Hint("Market values are in each stock's own currency.", Modifier.padding(bottom = 6.dp))
    FixedTable(listOf("") + d.items.map { Words.label(it.instrument) }, rows.map { listOf(it.label) + it.values })
}

/** A table whose first column stays while the rest scrolls. Every row is one height on both sides, whatever wraps. */
@Composable
fun FixedTable(head: List<String>, rows: List<List<String>>, numbers: Boolean = true, cell: @Composable (String, Boolean) -> Unit = { text, bold -> Text(text, style = if (bold) Type.label else Type.small, textAlign = if (numbers) TextAlign.End else TextAlign.Start) }) {
    val scroll = rememberScrollState()
    // Widths that leave part of the next column in sight, so it shows that there is more; they grow with the text.
    val (first, other) = with(LocalDensity.current) { 108.sp.toDp() to (if (numbers) 92.sp else 150.sp).toDp() }
    Column(Modifier.fillMaxWidth().clip(Rounded).border(1.dp, Loft.line, Rounded)) {
        (listOf(head) + rows).forEachIndexed { i, row ->
            if (i > 0) Line()
            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min).semantics(mergeDescendants = true) {}) {
                Box(Modifier.width(first).fillMaxHeight().background(Loft.panel).padding(horizontal = 10.dp, vertical = 9.dp), contentAlignment = Alignment.CenterStart) { if (numbers) Text(row.firstOrNull().orEmpty(), style = Type.label) else cell(row.firstOrNull().orEmpty(), true) }
                Row(Modifier.weight(1f).horizontalScroll(scroll), verticalAlignment = Alignment.CenterVertically) {
                    row.drop(1).forEach { value ->
                        Box(Modifier.width(other).padding(horizontal = 7.dp, vertical = 9.dp), contentAlignment = if (numbers) Alignment.CenterEnd else Alignment.CenterStart) { cell(value, i == 0) }
                    }
                }
            }
        }
    }
}

/** Where the return of the last years came from. */
@Composable
private fun Splits(d: Compared) {
    val split = d.items.mapNotNull { x -> x.split?.let { x to it } }
    if (split.isEmpty()) return
    SectionTitle("Where ${Words.plural(split.first().second.years, "year")} of return came from")
    split.forEach { (x, s) ->
        Text("${Words.label(x.instrument)}: ${Money.pct(s.total, 0)} a year", style = Type.strong, modifier = Modifier.padding(top = 8.dp))
        Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("Profit grew" to s.profit, "Price paid for it" to s.pricePaid, "Dividends" to s.dividends).forEach { (label, v) ->
                Column(Modifier.weight(1f).semantics(mergeDescendants = true) {}) {
                    Change(v, Type.label, 0)
                    Text(label, style = Type.tiny, color = Loft.quiet, textAlign = TextAlign.Start)
                }
            }
        }
        Line(Modifier.padding(top = 8.dp))
    }
    Hint("Profit growth, the change in what a buyer pays for that profit, and dividends. Growth can repeat; paying more for the same profit seldom does.", Modifier.padding(top = 8.dp))
}
