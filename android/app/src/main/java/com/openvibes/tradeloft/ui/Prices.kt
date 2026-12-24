package com.openvibes.tradeloft.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathFillType
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.Quote
import com.openvibes.tradeloft.logic.Money
import kotlin.math.abs

/** Tells the model which prices to keep current while this is on screen. */
@Composable
fun KeepCurrent(model: Model, ids: List<String>) {
    DisposableEffect(ids) {
        val key = Any()
        model.watching[key] = ids
        onDispose { model.watching.remove(key) }
    }
}

/** The newer of what the screen read and what arrived since. */
fun Model.quote(id: String, read: Quote?): Quote? {
    val live = quotes[id] ?: return read
    return if (read?.at != null && (live.at ?: "") < read.at) read else live
}

/** A price; when it changes its background lights up for half a second. Its width never moves the rest. */
@Composable
fun PriceText(model: Model, x: Instrument, read: Quote?, style: TextStyle = Type.price, modifier: Modifier = Modifier) {
    val quote = model.quote(x.id, read)
    val price = quote?.price
    var last by remember(x.id) { mutableStateOf(price) }
    var rose by remember(x.id) { mutableStateOf(true) }
    val glow = remember(x.id) { Animatable(0f) }
    LaunchedEffect(price) {
        val before = last
        last = price
        if (before == null || price == null || before == price || Loft.simple) return@LaunchedEffect
        rose = price > before
        glow.snapTo(0.45f)
        glow.animateTo(0f, tween(500, easing = LinearEasing))
    }
    Text(
        Money.price(price, x.currency, x.kind), style = style, color = if (price == null) Loft.quiet else Loft.chalk, maxLines = 1,
        modifier = modifier.drawBehind {
            if (glow.value > 0f) {
                val grow = 3.dp.toPx()
                drawRoundRect(
                    (if (rose) Loft.up else Loft.down).copy(alpha = glow.value), Offset(-grow, 0f), Size(size.width + 2 * grow, size.height), CornerRadius(4.dp.toPx()),
                )
            }
        },
    )
}

/** Today's change: a triangle, a sign and the number. */
@Composable
fun ChangeText(model: Model, id: String, read: Quote?, style: TextStyle = Type.label, decimals: Int = 1) = Change(model.quote(id, read)?.pct, style, decimals)

@Composable
fun Change(pct: Double?, style: TextStyle = Type.label, decimals: Int = 1, after: String = "") {
    val spoken = Money.spoken(pct, decimals) + after
    val flat = pct == null || abs(pct) < 0.05
    Row(Modifier.clearAndSetSemantics { contentDescription = spoken }, verticalAlignment = Alignment.CenterVertically) {
        if (!flat) {
            Arrow(pct!! > 0, 8.dp)
            Spacer(Modifier.width(3.dp))
        }
        Text(Money.pct(pct, decimals) + after, style = style, color = Loft.way(pct), maxLines = 1)
    }
}

@Composable
fun Arrow(up: Boolean, size: Dp = 9.dp) {
    Canvas(Modifier.size(size)) {
        val w = this.size.width
        val h = this.size.height * 0.8f
        val path = Path().apply {
            fillType = PathFillType.NonZero
            if (up) {
                moveTo(0f, h); lineTo(w / 2, 0f); lineTo(w, h)
            } else {
                moveTo(0f, 0f); lineTo(w / 2, h); lineTo(w, 0f)
            }
            close()
        }
        drawPath(path, if (up) Loft.up else Loft.down)
    }
}
