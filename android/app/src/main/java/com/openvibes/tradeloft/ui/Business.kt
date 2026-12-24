package com.openvibes.tradeloft.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Company
import com.openvibes.tradeloft.data.Health
import com.openvibes.tradeloft.data.Horizon
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.Period
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus
import kotlinx.coroutines.delay
import java.io.IOException
import kotlin.math.abs
import kotlin.math.roundToInt

@Composable
fun LabelledSlider(label: String, value: Float, range: ClosedFloatingPointRange<Float>, shown: String, onChange: (Float) -> Unit) {
    Column(Modifier.fillMaxWidth()) {
        Text("$label $shown", style = Type.body)
        Slider(
            value, onChange, valueRange = range,
            modifier = Modifier.semantics {
                contentDescription = label
                stateDescription = shown
            },
            colors = SliderDefaults.colors(thumbColor = Loft.chalk, activeTrackColor = Loft.quiet, inactiveTrackColor = Loft.line),
        )
    }
}

/** What must be true for today's price to pay, and what happens with your own two numbers. [bend] gets the two horizons that change. */
@Composable
fun NeedsPart(model: Model, x: Instrument, business: List<Horizon>, company: Company, bend: (List<Horizon>?) -> Unit) {
    val middle = business.firstOrNull()?.case?.cases?.middle ?: return
    val startGrowth = (middle.growth ?: 10.0).roundToInt().toFloat().coerceIn(-10f, 45f)
    val startPe = (middle.exitPe ?: company.metrics["pe_median"]?.value ?: 20.0).roundToInt().toFloat().coerceIn(5f, 100f)
    var growth by rememberSaveable(x.id) { mutableFloatStateOf(startGrowth) }
    var pe by rememberSaveable(x.id) { mutableFloatStateOf(startPe) }
    var touched by rememberSaveable(x.id) { mutableStateOf(false) }
    var shown by remember(x.id) { mutableStateOf<List<Horizon>?>(null) }
    var error by remember(x.id) { mutableStateOf<String?>(null) }
    val g = growth.roundToInt()
    val p = pe.roundToInt()
    LaunchedEffect(g, p, touched) {
        if (!touched) return@LaunchedEffect
        delay(120)
        try {
            shown = model.api.whatIf(x.id, g, p)
            error = null
            bend(shown)
        } catch (e: IOException) {
            if (!model.ended(e)) error = e.message
        }
    }

    SectionTitle("What today's price needs")
    val now = shown ?: business
    val five = now.firstOrNull()?.case ?: return
    val ten = now.getOrNull(1)?.case
    Panel {
        Text(
            "If profit grows ${Money.num(five.cases.middle.growth ?: g.toDouble(), 0)}% a year at first and the market ends up paying $p times profit, holding it returns " +
                "${Money.pct(five.cases.middle.aYear)} a year over 5 years" + (ten?.let { " and ${Money.pct(it.cases.middle.aYear)} over 10" } ?: "") + ".",
            style = Type.body,
        )
        val needs = five.needs
        if (needs.growth != null) {
            Hint(
                "For a fair ${Money.num(needs.forReturn, 0)}% a year, profit has to grow ${Money.num(needs.growth, 0)}% every year for 5 years." +
                    (needs.had?.let { " In the last three it grew ${Money.num(it, 0)}% a year." } ?: ""),
                Modifier.padding(top = 8.dp),
            )
        }
        Spacer(Modifier.height(14.dp))
        LabelledSlider("Profit grows each year by", growth, -10f..45f, "${Money.num(g.toDouble(), 0)}%") { growth = it; touched = true }
        LabelledSlider("In the end the market pays", pe, 5f..100f, "$p times profit") { pe = it; touched = true }
        error?.let { Hint(it) }
        if (touched) {
            TextLink("Back to the middle case", {
                touched = false
                growth = startGrowth
                pe = startPe
                shown = null
                error = null
                bend(null)
            })
        }
    }
}

private val order = listOf(
    "mcap", "pe", "pe_median", "roe", "roce", "sales_3y", "profit_3y", "debt_equity", "pb", "margin", "op_margin", "sales_yoy", "profit_yoy",
    "cover", "yield", "fcf_yield", "cash_profit", "dilution",
)

@Composable
fun BusinessPart(x: Instrument, company: Company, health: List<Health>) {
    if (!company.have) {
        if (x.kind == "stock") {
            SectionTitle("The business")
            Hint(company.note.ifBlank { "No reported figures for it yet." })
        }
        return
    }
    var all by rememberSaveable { mutableStateOf(false) }
    SectionTitle("The business")
    Hint(listOf("Worked out from reported figures, ${company.basis}", "Source: ${Words.source(company.source)}", company.note).filter { it.isNotBlank() }.joinToString(". ") { it.trimEnd('.') } + ".")
    val keys = order.filter { it in company.metrics } + company.metrics.keys.filter { it !in order }
    Column(Modifier.padding(top = 8.dp)) {
        (if (all) keys else keys.take(8)).forEach { k ->
            val m = company.metrics.getValue(k)
            Fact(m.label, Money.figure(k, m.value, m.unit, company.currency), detail = m.about)
            Line()
        }
    }
    if (keys.size > 8) TextLink(if (all) "Fewer figures" else "All ${keys.size} figures", { all = !all })

    val years = company.years
    Row(Modifier.fillMaxWidth().padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        History("Sales", years, company.currency, { it.period.take(4) }, { it.sales }, Modifier.weight(1f))
        History("Profit", years, company.currency, { it.period.take(4) }, { it.profit }, Modifier.weight(1f))
    }
    Row(Modifier.fillMaxWidth().padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        History("Free cash", years, company.currency, { it.period.take(4) }, { it.cash }, Modifier.weight(1f))
        History("Profit by quarter", company.quarters, company.currency, { Times.month(it.period) }, { it.profit }, Modifier.weight(1f))
    }

    if (health.isNotEmpty()) {
        Text("${health.count { it.ok == true }} of ${health.count { it.ok != null }} business checks pass", style = Type.name, modifier = Modifier.padding(top = 20.dp, bottom = 4.dp))
        health.forEach { h ->
            val word = when (h.ok) {
                true -> "Yes"
                false -> "No"
                null -> "Unknown"
            }
            Fact(realMinus(h.text), word)
        }
    }
}

/** A small row of bars with its newest value in words. Below the line means a loss. */
@Composable
private fun History(title: String, rows: List<Period>, currency: String, label: (Period) -> String, value: (Period) -> Double?, modifier: Modifier) {
    val shown = rows.mapNotNull { r -> value(r)?.let { label(r) to it } }.takeLast(8)
    if (shown.size < 2) return Spacer(modifier)
    Column(modifier.semantics(mergeDescendants = true) { contentDescription = "$title: " + shown.joinToString(", ") { (l, v) -> "$l ${Money.big(v, currency)}" } }) {
        Text(title, style = Type.label)
        Hint("${Money.big(shown.last().second, currency)} in ${shown.last().first}", Modifier.padding(bottom = 6.dp))
        Canvas(Modifier.fillMaxWidth().height(64.dp)) {
            val high = maxOf(shown.maxOf { it.second }, 0.0)
            val low = minOf(shown.minOf { it.second }, 0.0)
            val span = (high - low).takeIf { it > 0 } ?: 1.0
            val zero = (size.height * (high / span)).toFloat()
            val slot = size.width / shown.size
            shown.forEachIndexed { i, (_, v) ->
                val h = (size.height * abs(v) / span).toFloat().coerceAtLeast(1f)
                drawRoundRect(
                    if (v < 0) Loft.down else if (i == shown.lastIndex) Loft.chalk else Loft.edge,
                    Offset(slot * i + slot * 0.14f, if (v < 0) zero else zero - h), Size(slot * 0.72f, h), CornerRadius(2.dp.toPx()),
                )
            }
            drawLine(Loft.line, Offset(0f, zero), Offset(size.width, zero), 1.dp.toPx())
        }
        Hint("${shown.first().first} to ${shown.last().first}", Modifier.padding(top = 3.dp))
    }
}
