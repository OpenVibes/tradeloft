package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Chart
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.latest
import com.openvibes.tradeloft.logic.Block
import com.openvibes.tradeloft.logic.Words

/** `{{chart HAL 1Y}}` and its kin: always today's data, whatever day the page was written. */
@Composable
fun LiveBlock(model: Model, block: Block.Live) {
    val stock = block.stocks.firstOrNull()
    when {
        stock == null -> Unknown(block)
        block.kind == "chart" -> LiveChart(model, stock, block.span)
        block.kind == "compare" -> LiveCompare(model, block)
        block.kind == "horizons" || block.kind == "evidence" || block.kind == "ducks" || block.kind == "stock" -> LiveStock(model, stock, block.kind)
        else -> Unknown(block)
    }
}

@Composable
private fun Unknown(block: Block.Live) = Hint("This app can't draw “${block.kind} ${block.stocks.joinToString(", ")}”.")

private fun drawn(chart: Chart, asked: String) = Instrument(
    chart.id.ifBlank { asked }, chart.id.substringAfter(':').ifBlank { asked }, chart.id.substringAfter(':').ifBlank { asked },
    kind = if (chart.id.startsWith("IDX:")) "index" else "stock", currency = chart.currency,
)

@Composable
private fun LiveChart(model: Model, stock: String, span: String) {
    val got = loadKept(model, stock, span, on = setOf("close")) { it.chart(stock, span) }
    val chart = got.value ?: return Waiting(got)
    val x = drawn(chart, stock)
    Panel(color = Loft.chart, pad = 12.dp) {
        TextLink(x.symbol, { model.open(Place.Stock(x.id)) })
        PriceChart(x, chart)
        CopyLine(got, "Chart from")
    }
}

@Composable
private fun LiveCompare(model: Model, block: Block.Live) {
    val got = load(model, block) { api ->
        // {{compare 3}} names a saved comparison.
        val saved = block.stocks.singleOrNull()?.toIntOrNull()
        val ids = if (saved != null) api.comparison(saved, block.span).latest().comparison.stocks.map { it.id } else block.stocks
        api.compare(ids.take(MOST_COMPARED), block.span)
    }
    val d = got.value ?: return Waiting(got)
    KeepCurrent(model, remember(d.ids) { d.items.map { it.id } })
    Column {
        HorizonTable(model, d)
        TextLink("Open the whole comparison", { model.open(Place.Compare(d.items.map { it.id })) })
    }
}

@Composable
private fun LiveStock(model: Model, stock: String, kind: String) {
    val got = loadKept(model, stock, on = setOf("close")) { it.stock(stock) }
    val s = got.value ?: return Waiting(got)
    val x = s.instrument
    when (kind) {
        "stock" -> {
            KeepCurrent(model, remember(x.id) { listOf(x.id) })
            Panel(onClick = { model.open(Place.Stock(x.id)) }) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(Words.label(x), style = Type.name)
                        if (x.name != Words.label(x)) Hint(x.name)
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        PriceText(model, x, s.quote)
                        ChangeText(model, x.id, s.quote)
                    }
                }
                TrendWord(s.trend.state, s.trend.word, modifier = Modifier.padding(top = 6.dp))
            }
        }
        "horizons" -> Column(Modifier.fillMaxWidth()) {
            TextLink("${Words.label(x)} over six horizons", { model.open(Place.Stock(x.id)) })
            val view = s.view
            if (view == null) Hint("Not enough price history for the horizons.") else BattenView(view.horizons, x.market, s.ducks)
        }
        else -> Column(Modifier.fillMaxWidth()) {
            TextLink("Reasons on ${Words.label(x)}", { model.open(Place.Stock(x.id)) })
            if (s.ducks.isEmpty()) Hint("None written yet.")
            s.ducks.forEach { DuckRow(it) }
        }
    }
}
