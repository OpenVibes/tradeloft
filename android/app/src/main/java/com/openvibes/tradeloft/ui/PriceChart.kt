package com.openvibes.tradeloft.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.awaitHorizontalTouchSlopOrCancellation
import androidx.compose.foundation.gestures.horizontalDrag
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Chart
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.logic.ChartMath
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private val clock = DateTimeFormatter.ofPattern("HH:mm")

/** Press and drag sideways to read a place on a chart; up and down still scrolls the page. [read] gets 0..1, or null at the end. */
@Composable
fun Modifier.readAcross(read: (Float?) -> Unit): Modifier {
    val tell by rememberUpdatedState(read)
    return pointerInput(Unit) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            tell(down.position.x / size.width)
            val drag = awaitHorizontalTouchSlopOrCancellation(down.id) { change, _ -> change.consume() }
            if (drag != null) {
                tell(drag.position.x / size.width)
                horizontalDrag(drag.id) {
                    it.consume()
                    tell(it.position.x / size.width)
                }
            }
            tell(null)
        }
    }
}

/** A line through [values], broken where there is none. */
fun DrawScope.line(values: List<Double?>, color: Color, width: Float, x: (Int) -> Float, y: (Double) -> Float, dash: PathEffect? = null) {
    val path = Path()
    var down = false
    values.forEachIndexed { i, v ->
        if (v == null || !v.isFinite()) {
            down = false
        } else {
            if (down) path.lineTo(x(i), y(v)) else path.moveTo(x(i), y(v))
            down = true
        }
    }
    drawPath(path, color, style = Stroke(width, cap = StrokeCap.Round, join = StrokeJoin.Round, pathEffect = dash))
}

/** Hairlines with their numbers in the space at the right; returns how wide the plot is. */
fun DrawScope.grid(measure: TextMeasurer, ticks: List<Double>, label: (Double) -> String, y: (Double) -> Float): Float {
    val texts = ticks.map { it to measure.measure(label(it), Type.tiny) }
    val plot = size.width - (texts.maxOfOrNull { it.second.size.width } ?: 0) - 6.dp.toPx()
    texts.forEach { (tick, text) ->
        val at = y(tick)
        drawLine(Loft.line, Offset(0f, at), Offset(plot, at), 1.dp.toPx())
        drawText(text, Loft.quiet, Offset(size.width - text.size.width, (at - text.size.height / 2).coerceIn(0f, size.height - text.size.height)))
    }
    return plot
}

fun DrawScope.dashes(on: Float = 5f, off: Float = 4f): PathEffect = PathEffect.dashPathEffect(floatArrayOf(on.dp.toPx(), off.dp.toPx()))

/** How much of the canvas is plot; the rest holds the numbers. Written while drawing, read when a finger comes down. */
class PlotShare(var value: Float = 1f)

/**
 * Price, averages and the trend strip. A day chart has points instead of days, and yesterday's close as its level.
 * [now] moves the last day along while the market is open.
 */
@Composable
fun PriceChart(x: Instrument, chart: Chart, now: Double? = null, modifier: Modifier = Modifier) {
    if (chart.points.size >= 2) return DayChart(x, chart, modifier)
    val closes = remember(chart, now) { if (chart.live && now != null) chart.closes.dropLast(1) + now else chart.closes }
    val share = remember { PlotShare() }
    val days = remember(chart) { chart.days }
    if (closes.count { it.isFinite() } < 2) return Hint("No prices for this span yet.", modifier.padding(vertical = 40.dp))
    val stretches = remember(chart) { ChartMath.stretches(days, chart.strip) }
    var place by remember(chart) { mutableStateOf<Float?>(null) }
    val measure = rememberTextMeasurer()

    val real = closes.filter { it.isFinite() }
    val low = minOf(real.min(), chart.s50.filterNotNull().minOrNull() ?: Double.MAX_VALUE, chart.s200.filterNotNull().minOrNull() ?: Double.MAX_VALUE)
    val high = maxOf(real.max(), chart.s50.filterNotNull().maxOrNull() ?: 0.0, chart.s200.filterNotNull().maxOrNull() ?: 0.0)
    val move = (real.last() / real.first() - 1) * 100
    val whole = "${Money.pct(move)} from ${Times.dayWithYear(days.first())} to ${Times.dayWithYear(days.last())}"
    val index = place?.let { ChartMath.indexAt(it, share.value, closes.size) }
    val reading = index?.let { i ->
        listOfNotNull(
            "${Times.dayWithYear(days[i])}: ${Money.price(closes[i], x.currency, x.kind)}",
            Words.lower(Words.trend(ChartMath.stateOn(days[i], chart.strip))).takeIf { chart.strip.isNotEmpty() },
            chart.s50.getOrNull(i)?.let { "50-day ${Money.num(it, 0)}" },
            chart.s200.getOrNull(i)?.let { "200-day ${Money.num(it, 0)}" },
        ).joinToString(", ")
    }
    val spoken = "${x.name} ${Money.spoken(move)} from ${Times.dayWithYear(days.first())} to ${Times.dayWithYear(days.last())}, " +
        "between ${Money.price(real.min(), x.currency, x.kind)} and ${Money.price(real.max(), x.currency, x.kind)}, now in this trend: ${Words.trend(stretches.last().state)}."

    Reading(reading ?: whole)
    Canvas(
        modifier.fillMaxWidth().height(250.dp).semantics { contentDescription = spoken }.readAcross { place = it },
    ) {
        val strip = 16.dp.toPx()
        val dates = 20.dp.toPx()
        val top = 8.dp.toPx()
        val bottom = size.height - strip - dates - 10.dp.toPx()
        val span = (high - low).takeIf { it > 0 } ?: 1.0
        val y = { v: Double -> bottom - ((v - low) / span).toFloat() * (bottom - top) }
        val plot = grid(measure, ChartMath.ticks(low, high), { axis(it, x) }, y)
        share.value = plot / size.width
        val at = { i: Int -> plot * i / (closes.size - 1) }

        line(chart.s200, Loft.quiet, 1.5.dp.toPx(), at, y, dashes())
        line(chart.s50, Loft.quiet, 1.5.dp.toPx(), at, y)
        line(closes, Loft.chalk, 2.dp.toPx(), at, y)
        drawCircle(Loft.chalk, 3.5.dp.toPx(), Offset(at(closes.lastIndex), y(real.last())))
        trendStrip(stretches, closes.size, plot, size.height - dates - strip, strip)
        dateLine(measure, days, plot, size.height)

        if (index != null) {
            val here = at(index)
            drawLine(Loft.chalk, Offset(here, top), Offset(here, size.height - dates), 1.dp.toPx())
            closes[index].takeIf { it.isFinite() }?.let { drawCircle(Loft.chalk, 5.dp.toPx(), Offset(here, y(it))) }
        }
    }
    ChartKey(chart, stretches)
}

/** Higher in the strip is better, so the states can be told apart without their colours. */
private fun DrawScope.trendStrip(stretches: List<ChartMath.Stretch>, count: Int, plot: Float, top: Float, height: Float) {
    drawLine(Loft.line, Offset(0f, top + height), Offset(plot, top + height), 1.dp.toPx())
    val slot = plot / count
    stretches.forEach { s ->
        val part = when (s.state) {
            "up" -> 1f
            "weakening" -> 0.72f
            "recovering" -> 0.46f
            "down" -> 0.22f
            else -> 0f
        }
        if (part > 0) drawRect(Loft.trend(s.state), Offset(slot * s.from, top + height * (1 - part)), Size(slot * (s.to - s.from + 1), height * part))
    }
}

private fun DrawScope.dateLine(measure: TextMeasurer, days: List<String>, plot: Float, height: Float) {
    val long = days.size > 300
    val word = { d: String -> if (long) Times.month(d) else Times.day(d) }
    val first = measure.measure(word(days.first()), Type.tiny)
    val last = measure.measure(word(days.last()), Type.tiny)
    val middle = measure.measure(word(days[days.size / 2]), Type.tiny)
    val y = height - first.size.height
    drawText(first, Loft.quiet, Offset(0f, y))
    drawText(last, Loft.quiet, Offset(plot - last.size.width, y))
    val x = (plot - middle.size.width) / 2
    if (x > first.size.width + 12 && x + middle.size.width < plot - last.size.width - 12) drawText(middle, Loft.quiet, Offset(x, y))
}

private fun axis(v: Double, x: Instrument) = if (x.kind == "rate") Money.num(v, 2) else Money.num(v, if (v < 100) 1 else 0, x.currency == "INR")

@Composable
fun Reading(text: String) = Text(text, style = Type.small, minLines = 2, modifier = Modifier.fillMaxWidth().padding(bottom = 4.dp))

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ChartKey(chart: Chart, stretches: List<ChartMath.Stretch>) {
    FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(14.dp)) {
        if (chart.s50.any { it != null }) KeyItem("50-day average") { drawLine(Loft.quiet, Offset(0f, center.y), Offset(size.width, center.y), 1.5.dp.toPx()) }
        if (chart.s200.any { it != null }) KeyItem("200-day average") { drawLine(Loft.quiet, Offset(0f, center.y), Offset(size.width, center.y), 1.5.dp.toPx(), pathEffect = dashes()) }
        listOf("up", "weakening", "recovering", "down").filter { s -> stretches.any { it.state == s } }.forEach { s ->
            KeyItem(Words.trend(s)) { drawRect(Loft.trend(s), Offset(0f, size.height * 0.2f), Size(size.width, size.height * 0.6f)) }
        }
    }
}

@Composable
fun KeyItem(text: String, mark: DrawScope.() -> Unit) {
    Row(Modifier.defaultMinSize(minHeight = 24.dp), verticalAlignment = Alignment.CenterVertically) {
        Canvas(Modifier.size(width = 16.dp, height = 12.dp)) { mark() }
        Text(text, style = Type.tiny, color = Loft.quiet, modifier = Modifier.padding(start = 6.dp))
    }
}

@Composable
private fun DayChart(x: Instrument, chart: Chart, modifier: Modifier) {
    val points = chart.points
    val prev = chart.prev
    val share = remember { PlotShare() }
    var place by remember(chart) { mutableStateOf<Float?>(null) }
    val measure = rememberTextMeasurer()
    fun time(i: Int) = Instant.ofEpochSecond(points[i].t).atZone(ZoneId.systemDefault()).format(clock)
    val day = Words.upper(Times.ahead(Instant.ofEpochSecond(points[0].t).atZone(ZoneId.systemDefault()).toLocalDate().toString()))
    val low = minOf(points.minOf { it.c }, prev ?: Double.MAX_VALUE)
    val high = maxOf(points.maxOf { it.c }, prev ?: 0.0)
    val move = prev?.let { (points.last().c / it - 1) * 100 }
    val index = place?.let { ChartMath.indexAt(it, share.value, points.size) }
    Reading(
        if (index != null) "${time(index)}: ${Money.price(points[index].c, x.currency, x.kind)}"
        else "$day from ${time(0)} to ${time(points.lastIndex)}" + (prev?.let { ", against the last close of ${Money.price(it, x.currency, x.kind)}" } ?: ""),
    )
    val spoken = "${x.name}, ${Words.lower(day)}, ${Money.spoken(move)}, between ${Money.price(points.minOf { it.c }, x.currency, x.kind)} and ${Money.price(points.maxOf { it.c }, x.currency, x.kind)}."
    Canvas(modifier.fillMaxWidth().height(230.dp).semantics { contentDescription = spoken }.readAcross { place = it }) {
        val top = 8.dp.toPx()
        val bottom = size.height - 26.dp.toPx()
        val span = (high - low).takeIf { it > 0 } ?: 1.0
        val y = { v: Double -> bottom - ((v - low) / span).toFloat() * (bottom - top) }
        val plot = grid(measure, ChartMath.ticks(low, high), { axis(it, x) }, y)
        share.value = plot / size.width
        val at = { i: Int -> plot * i / points.lastIndex }
        prev?.let { drawLine(Loft.quiet, Offset(0f, y(it)), Offset(plot, y(it)), 1.5.dp.toPx(), pathEffect = dashes()) }
        line(points.map { it.c }, Loft.chalk, 2.dp.toPx(), at, y)
        drawCircle(Loft.chalk, 3.5.dp.toPx(), Offset(at(points.lastIndex), y(points.last().c)))
        val first = measure.measure(time(0), Type.tiny)
        val last = measure.measure(time(points.lastIndex), Type.tiny)
        drawText(first, Loft.quiet, Offset(0f, size.height - first.size.height))
        drawText(last, Loft.quiet, Offset(plot - last.size.width, size.height - last.size.height))
        if (index != null) {
            drawLine(Loft.chalk, Offset(at(index), top), Offset(at(index), bottom), 1.dp.toPx())
            drawCircle(Loft.chalk, 5.dp.toPx(), Offset(at(index), y(points[index].c)))
        }
    }
    if (prev != null) KeyItem("Last close") { drawLine(Loft.quiet, Offset(0f, center.y), Offset(size.width, center.y), 1.5.dp.toPx(), pathEffect = dashes()) }
}
