package com.openvibes.tradeloft.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Lines
import com.openvibes.tradeloft.logic.ChartMath
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/** Total returns from the same day. [names] fixes the order, and with it the colours. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LinesChart(lines: Lines, names: List<Pair<String, String>>) {
    val shown = remember(lines, names) {
        names.mapIndexedNotNull { i, (id, name) ->
            val values = lines.series[id].orEmpty().map { (it.getOrNull(1) as? JsonPrimitive)?.doubleOrNull }
            if (values.count { it != null } < 2) null else Triple(i, name, values)
        }
    }
    val days = remember(lines) { lines.series.values.maxByOrNull { it.size }.orEmpty().map { (it.getOrNull(0) as? JsonPrimitive)?.contentOrNull.orEmpty() } }
    if (shown.isEmpty() || days.size < 2) return Hint("Not enough shared days to draw this span.", Modifier.padding(vertical = 24.dp))
    var place by remember(lines) { mutableStateOf<Float?>(null) }
    val measure = rememberTextMeasurer()
    val share = remember { PlotShare() }
    val index = place?.let { ChartMath.indexAt(it, share.value, days.size) }
    val from = Times.dayWithYear(days.first())
    Reading(
        when {
            index != null -> "${Times.dayWithYear(days[index])}: " + shown.joinToString(", ") { (_, name, v) -> "$name ${Money.pct(v.getOrNull(index), 0)}" }
            lines.shortened -> "From $from, the first day all of them traded. Dividends included."
            else -> "Total return from $from, dividends included."
        },
    )
    val spoken = "Total return since $from: " + shown.joinToString(", ") { (_, name, v) -> "$name ${Money.spoken(v.lastOrNull { it != null }, 0)}" } + "."
    val all = shown.flatMap { it.third.filterNotNull() }
    val low = minOf(all.min(), 0.0)
    val high = maxOf(all.max(), 0.0)
    Canvas(Modifier.fillMaxWidth().height(230.dp).semantics { contentDescription = spoken }.readAcross { place = it }) {
        val top = 8.dp.toPx()
        val bottom = size.height - 26.dp.toPx()
        val span = (high - low).takeIf { it > 0 } ?: 1.0
        val y = { v: Double -> bottom - ((v - low) / span).toFloat() * (bottom - top) }
        val plot = grid(measure, ChartMath.ticks(low, high), { Money.pct(it, 0) }, y)
        share.value = plot / size.width
        val at = { i: Int -> plot * i / (days.size - 1) }
        drawLine(Loft.edge, Offset(0f, y(0.0)), Offset(plot, y(0.0)), 1.dp.toPx())
        shown.forEach { (i, _, values) -> line(values, Loft.series[i % Loft.series.size], 2.dp.toPx(), at, y) }
        val first = measure.measure(Times.month(days.first()), Type.tiny)
        val last = measure.measure(Times.month(days.last()), Type.tiny)
        drawText(first, Loft.quiet, Offset(0f, size.height - first.size.height))
        drawText(last, Loft.quiet, Offset(plot - last.size.width, size.height - last.size.height))
        if (index != null) {
            drawLine(Loft.chalk, Offset(at(index), top), Offset(at(index), bottom), 1.dp.toPx())
            shown.forEach { (i, _, values) ->
                values.getOrNull(index)?.let {
                    drawCircle(Loft.chart, 6.dp.toPx(), Offset(at(index), y(it)))
                    drawCircle(Loft.series[i % Loft.series.size], 4.dp.toPx(), Offset(at(index), y(it)))
                }
            }
        }
    }
    FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        shown.forEach { (i, name, values) ->
            KeyItem("$name ${Money.pct(values.lastOrNull { it != null }, 0)}") {
                drawLine(Loft.series[i % Loft.series.size], Offset(0f, center.y), Offset(size.width, center.y), 3.dp.toPx())
            }
        }
    }
}
