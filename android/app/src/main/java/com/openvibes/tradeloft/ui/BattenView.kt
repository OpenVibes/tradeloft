package com.openvibes.tradeloft.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.spring
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Duck
import com.openvibes.tradeloft.data.Horizon
import com.openvibes.tradeloft.logic.Batten
import com.openvibes.tradeloft.logic.Words
import kotlinx.coroutines.launch

/** The leans of these horizons, on springs: when a number changes the strip bends to its new shape. */
@Composable
private fun bent(horizons: List<Horizon>, market: String): List<Float> {
    val goals = horizons.map { Batten.lean(it, market) }
    if (Loft.simple) return goals
    val springs = remember(goals.size) { goals.map { Animatable(0f) } }
    LaunchedEffect(goals) {
        springs.forEachIndexed { i, s -> launch { s.animateTo(goals[i], spring(dampingRatio = 0.55f, stiffness = 130f)) } }
    }
    return springs.map { it.value }
}

/** Only horizons with a view hold the strip; it ends where the last of them does. */
private fun DrawScope.strip(horizons: List<Horizon>, leans: List<Float>, middle: Float, reach: Float, width: Float): Batten.Curve {
    val column = size.width / horizons.size
    val known = horizons.indices.filter { Batten.known(horizons[it]) }
    val curve = Batten.Curve(FloatArray(known.size) { column * (known[it] + 0.5f) }, FloatArray(known.size) { middle - leans[known[it]] * reach })
    if (known.isEmpty()) return curve
    val path = Path()
    val step = 3.dp.toPx()
    var x = column * known.first()
    val end = column * (known.last() + 1)
    path.moveTo(x, curve.at(x))
    while (x < end) {
        x = minOf(x + step, end)
        path.lineTo(x, curve.at(x))
    }
    drawPath(path, Loft.chalk, style = Stroke(width, cap = StrokeCap.Round))
    return curve
}

private fun DrawScope.level(y: Float) =
    drawLine(Loft.edge, Offset(0f, y), Offset(size.width, y), 1.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 4.dp.toPx())))

fun battenWords(horizons: List<Horizon>): String =
    "The six horizons as one curve. " + horizons.joinToString(". ") { "${Words.upper(Words.horizon(it.h))}: ${it.word}" } + "."

/** Just the curve, for places where the numbers stand beside it. */
@Composable
fun SmallBatten(horizons: List<Horizon>, market: String, modifier: Modifier = Modifier) {
    if (Loft.simple) return
    val leans = bent(horizons, market)
    Canvas(modifier.fillMaxWidth().height(40.dp).semantics { contentDescription = battenWords(horizons) }) {
        level(size.height / 2)
        strip(horizons, leans, size.height / 2, size.height / 2 - 5.dp.toPx(), 2.dp.toPx())
    }
}

/** Six horizons as one strip of wood, the reasons as ducks under it, and the story of the horizon that was tapped. */
@Composable
fun BattenView(horizons: List<Horizon>, market: String, ducks: List<Duck> = emptyList()) {
    if (horizons.isEmpty()) return
    var picked by rememberSaveable { mutableStateOf("1Y") }
    val at = horizons.indexOfFirst { it.h == picked }.coerceAtLeast(0)
    val leans = bent(horizons, market)
    val choose by rememberUpdatedState { i: Int -> picked = horizons[i.coerceIn(horizons.indices)].h }
    val flock = remember(ducks) { ducks.groupBy { it.horizon } }

    if (!Loft.simple) Canvas(
        Modifier.fillMaxWidth().height(190.dp)
            .semantics { contentDescription = battenWords(horizons) + " " + Words.plural(ducks.size, "reason holds it", "reasons hold it") + "." }
            .pointerInput(horizons.size) { detectTapGestures { choose((it.x / size.width * horizons.size).toInt()) } },
    ) {
        val column = size.width / horizons.size
        val middle = 84.dp.toPx()
        drawRoundRect(Loft.panel, Offset(column * at, 0f), Size(column, size.height + 20.dp.toPx()), CornerRadius(10.dp.toPx()))
        for (i in horizons.indices) {
            val x = column * (i + 0.5f)
            drawLine(Loft.line, Offset(x, 10.dp.toPx()), Offset(x, size.height), 1.dp.toPx())
        }
        level(middle)
        val curve = strip(horizons, leans, middle, 60.dp.toPx(), 2.5.dp.toPx())
        horizons.forEachIndexed { i, h ->
            val x = column * (i + 0.5f)
            if (!Batten.known(h)) return@forEachIndexed
            drawCircle(Loft.chalk, (if (i == at) 5.5.dp else 3.5.dp).toPx(), Offset(x, curve.at(x)))
            // Two abreast and two deep is what fits; the list below the curve has them all.
            val held = flock[h.h].orEmpty().sortedByDescending { it.weight }.take(4)
            val scale = 0.72.dp.toPx()
            held.forEachIndexed { k, d ->
                val row = k / 2
                val abreast = if (held.size - row * 2 >= 2) 2 else 1
                val cx = x + (k % 2 - (abreast - 1) / 2f) * 24.dp.toPx()
                val drop = if (d.status == "lifted") 11.dp.toPx() else 0f
                val y = curve.at(cx) + 7.dp.toPx() + row * 17.dp.toPx() + drop
                val color = when (d.status) {
                    "slipping" -> Loft.look
                    "lifted" -> Loft.edge
                    else -> Loft.chalk
                }
                duck(Offset(cx - DUCK_WIDTH * scale / 2, y), scale, color, filled = d.side != "against")
            }
        }
    }
    Row(Modifier.fillMaxWidth()) {
        horizons.forEachIndexed { i, h ->
            val on = i == at
            Column(
                Modifier.weight(1f).clip(if (Loft.simple) Rounded else RoundedCornerShape(bottomStart = 10.dp, bottomEnd = 10.dp))
                    .background(if (on) Loft.panel else Loft.floor)
                    .selectable(selected = on, role = Role.Tab) { picked = h.h }
                    .semantics { contentDescription = "${Words.horizon(h.h)}: ${h.word}" }
                    .defaultMinSize(minHeight = 52.dp).padding(vertical = 6.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Text(Words.horizonShort(h.h), style = Type.tiny, color = if (on) Loft.chalk else Loft.quiet, maxLines = 1, textAlign = TextAlign.Center)
                Text(Words.horizonNumber(h), style = Type.label, maxLines = 1)
            }
        }
    }
    HorizonStory(horizons[at], Modifier.padding(top = 10.dp))
    if (ducks.isNotEmpty() && !Loft.simple) Hint("Filled ducks speak for it, outlined ones against. A coloured one is slipping.", Modifier.padding(top = 8.dp))
}

/** One horizon in words: what it says, how sure, the range and the reasons. */
@Composable
fun HorizonStory(h: Horizon, modifier: Modifier = Modifier) {
    Panel(modifier) {
        Text("${Words.upper(Words.horizon(h.h))}: ${Words.lower(h.word)}", style = Type.name)
        Text(Words.horizonOdds(h), style = Type.body, modifier = Modifier.padding(top = 4.dp))
        Words.horizonRange(h).takeIf { it.isNotBlank() }?.let { Hint(it, Modifier.padding(top = 2.dp)) }
        h.why.forEach { Reason(it.text, it.way, Modifier.padding(top = 8.dp)) }
        Hint(
            if (h.case != null || h.kind == "business") "Arithmetic about growth and price, not a forecast." else "Odds from signals with small, measured effects.",
            Modifier.padding(top = 10.dp),
        )
    }
}

/** A reason with the way it points, as a triangle and for a screen reader as a word. */
@Composable
fun Reason(text: String, way: String, modifier: Modifier = Modifier) {
    val said = when (way) {
        "up" -> "Points up: $text"
        "down" -> "Points down: $text"
        else -> text
    }
    Row(modifier.semantics(mergeDescendants = true) { contentDescription = said }) {
        androidx.compose.foundation.layout.Box(Modifier.padding(top = 7.dp).width(16.dp)) {
            if (way == "up" || way == "down") Arrow(way == "up") else Dot(Loft.edge)
        }
        Text(text, style = Type.small, modifier = Modifier.weight(1f))
        Spacer(Modifier.width(2.dp))
    }
}
