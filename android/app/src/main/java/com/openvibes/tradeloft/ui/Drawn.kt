package com.openvibes.tradeloft.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.logic.Words

// The weight that holds a batten, in a box of 30 by 20.
private const val BODY = "M3 15.5C1.7 13 1 10.5 .8 8.2 3.3 8.6 5.4 9.7 7.2 11.2 9 9.9 11.3 9.4 13.5 9.8 13.9 9 14.2 8.4 14.6 7.9 13.3 4.5 15.8 1.1 19.5 1.2 " +
    "22.8 1.4 24.9 4 24.4 7 24.2 8.5 23.5 9.6 22.7 10.5 23.5 13.5 22.3 17.3 19.6 19H8.1C5.7 18.5 4.1 17.1 3 15.5Z"
private const val BEAK = "M25 4.6C26.8 4.3 28.2 4.9 29.3 6 28.2 7.2 26.6 7.6 25 7.2Z"
const val DUCK_WIDTH = 30f
const val DUCK_HEIGHT = 20f

private val body: Path by lazy(LazyThreadSafetyMode.NONE) { PathParser().parsePathString(BODY).toPath() }
private val beak: Path by lazy(LazyThreadSafetyMode.NONE) { PathParser().parsePathString(BEAK).toPath() }

/** [at] is the top left corner and [scale] turns the 30 by 20 box into pixels. An outlined duck speaks against. */
fun DrawScope.duck(at: Offset, scale: Float, color: Color, filled: Boolean) {
    withTransform({
        translate(at.x, at.y)
        scale(scale, scale, Offset.Zero)
    }) {
        if (filled) drawPath(body, color) else drawPath(body, color, style = Stroke(2f, join = StrokeJoin.Round))
        drawPath(beak, color)
        drawCircle(if (filled) Loft.floor else color, 1.2f, Offset(20.5f, 5.2f))
    }
}

@Composable
fun DuckMark(modifier: Modifier = Modifier, color: Color = Loft.chalk, filled: Boolean = true) {
    Canvas(modifier) { duck(Offset.Zero, minOf(size.width / DUCK_WIDTH, size.height / DUCK_HEIGHT), color, filled) }
}

private val bends = mapOf(
    "up" to "M2 11C8 10.5 14 8 22 2",
    "weakening" to "M2 11C8 4 14 1 22 6",
    "recovering" to "M2 3C8 11 14 12.5 22 7",
    "down" to "M2 2C10 2.5 16 5 22 11",
    "none" to "M2 7C8 5 16 9 22 7",
)
private val bendPaths by lazy(LazyThreadSafetyMode.NONE) { bends.mapValues { PathParser().parsePathString(it.value).toPath() } }

/** The state of a trend as a tiny bent strip. */
@Composable
fun TrendBend(state: String, modifier: Modifier = Modifier) {
    Canvas(modifier.size(width = 24.dp, height = 13.dp)) {
        val scale = size.width / 24f
        withTransform({ scale(scale, scale, Offset.Zero) }) {
            drawPath(bendPaths[state] ?: bendPaths.getValue("none"), Loft.trend(state), style = Stroke(2.5f, cap = StrokeCap.Round))
        }
    }
}

/** The bent strip and its word. */
@Composable
fun TrendWord(state: String, word: String = "", after: String = "", style: TextStyle = Type.small, modifier: Modifier = Modifier) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        TrendBend(state)
        Spacer(Modifier.width(7.dp))
        Text(word.ifBlank { Words.trend(state) } + after, style = style)
    }
}

/** The last three months as a line. The numbers beside it say the same, so a screen reader passes it by. */
@Composable
fun Spark(points: List<Double?>, modifier: Modifier = Modifier, color: Color = Loft.chalk) {
    val shown = points.filterNotNull()
    Canvas(modifier.clearAndSetSemantics {}) {
        if (shown.size < 2) return@Canvas
        val low = shown.min()
        val span = (shown.max() - low).takeIf { it > 0 } ?: 1.0
        val room = 3.dp.toPx()
        val path = Path()
        var end = Offset.Zero
        shown.forEachIndexed { i, v ->
            end = Offset(room + (size.width - 2 * room) * i / (shown.size - 1), room + (size.height - 2 * room) * (1 - ((v - low) / span).toFloat()))
            if (i == 0) path.moveTo(end.x, end.y) else path.lineTo(end.x, end.y)
        }
        drawPath(path, color, style = Stroke(1.6.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
        drawCircle(color, 2.6.dp.toPx(), end)
    }
}
