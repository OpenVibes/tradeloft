package com.openvibes.tradeloft.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.openvibes.tradeloft.R

/** A mould loft at night. There is one theme. */
object Loft {
    val floor = Color(0xFF14343B)
    val deep = Color(0xFF102A30)
    val panel = Color(0xFF1B424A)
    val chart = Color(0xFF17393F)
    val line = Color(0xFF2B5A62)
    /** Borders of things to touch: hairlines are too faint for that. */
    val edge = Color(0xFF7E9A9A)
    val chalk = Color(0xFFF3ECDC)
    val quiet = Color(0xFFAEC0BD)

    /** Only for what needs your eyes: unread, slipping, your turn, the main button. */
    val duck = Color(0xFFFFD84D)
    val up = Color(0xFF6FE3B0)
    val down = Color(0xFFFF7F6B)
    val weakening = Color(0xFFD8BD7F)
    val recovering = Color(0xFF8CC4DC)

    /** For charts with several stocks, in this order. The text beside them stays chalk. */
    val series = listOf(0xFF3F97F0, 0xFFE76624, 0xFF00A888, 0xFFD28E05, 0xFFE24D8B, 0xFF0AAC23, 0xFF9887EF, 0xFFC9785A).map { Color(it) }

    fun trend(state: String) = when (state) {
        "up" -> up
        "weakening" -> weakening
        "recovering" -> recovering
        "down" -> down
        else -> edge
    }

    /** The colour of a number; it always carries its own sign too. */
    fun way(v: Double?) = when {
        v == null || kotlin.math.abs(v) < 0.05 -> quiet
        v > 0 -> up
        else -> down
    }
}

@OptIn(ExperimentalTextApi::class)
private fun anek(width: Float) = FontFamily(
    listOf(400, 500, 600, 700).map {
        Font(R.font.anek, FontWeight(it), variationSettings = FontVariation.Settings(FontVariation.weight(it), FontVariation.width(width)))
    },
)

private val Body = anek(100f)
private val Title = anek(88f)
private val Price = anek(80f)

object Type {
    private const val TABULAR = "tnum"
    val title = TextStyle(fontFamily = Title, fontWeight = FontWeight.W600, fontSize = 28.sp, lineHeight = 32.sp)
    val heading = title.copy(fontSize = 20.sp, lineHeight = 25.sp)
    val name = title.copy(fontSize = 17.sp, lineHeight = 21.sp)
    val body = TextStyle(fontFamily = Body, fontWeight = FontWeight.W400, fontSize = 16.sp, lineHeight = 23.sp, fontFeatureSettings = TABULAR)
    val strong = body.copy(fontWeight = FontWeight.W600)
    val small = body.copy(fontSize = 14.sp, lineHeight = 19.sp)
    val label = small.copy(fontWeight = FontWeight.W600)
    val tiny = body.copy(fontSize = 12.5.sp, lineHeight = 16.sp)
    val bigPrice = TextStyle(fontFamily = Price, fontWeight = FontWeight.W600, fontSize = 36.sp, lineHeight = 40.sp, fontFeatureSettings = TABULAR)
    val price = bigPrice.copy(fontSize = 19.sp, lineHeight = 23.sp)
    val code = TextStyle(fontFamily = FontFamily.Monospace, fontSize = 13.sp, lineHeight = 19.sp)
}

@Composable
fun LoftTheme(content: @Composable () -> Unit) {
    val colors = darkColorScheme(
        primary = Loft.duck, onPrimary = Loft.floor, secondary = Loft.chalk, onSecondary = Loft.floor,
        secondaryContainer = Loft.line, onSecondaryContainer = Loft.chalk,
        background = Loft.floor, onBackground = Loft.chalk, surface = Loft.floor, onSurface = Loft.chalk,
        onSurfaceVariant = Loft.quiet, surfaceVariant = Loft.panel, surfaceContainer = Loft.panel, surfaceContainerLow = Loft.panel,
        surfaceContainerHigh = Loft.panel, surfaceContainerHighest = Loft.panel, outline = Loft.edge, outlineVariant = Loft.line,
        error = Loft.down, onError = Loft.floor,
    )
    val type = Typography(bodyLarge = Type.body, bodyMedium = Type.body, bodySmall = Type.small, labelLarge = Type.strong, titleLarge = Type.heading)
    MaterialTheme(colorScheme = colors, typography = type, content = content)
}
