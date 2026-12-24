package com.openvibes.tradeloft.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.openvibes.tradeloft.R

/** One set of colours. */
class Skin(
    val light: Boolean,
    val floor: Color,
    val deep: Color,
    val panel: Color,
    /** What slides up over the page. */
    val sheet: Color,
    val chart: Color,
    val line: Color,
    /** Borders of things to touch: hairlines are too faint for that. */
    val edge: Color,
    val chalk: Color,
    val quiet: Color,
    /** The yellow of the duck, as a surface. [onDuck] is written on it. */
    val duck: Color,
    val onDuck: Color,
    /** The same meaning as text, a dot or a line: yellow can't be read on white. */
    val look: Color,
    val button: Color,
    val onButton: Color,
    val up: Color,
    val down: Color,
    val weakening: Color,
    val recovering: Color,
    /** For charts with several stocks, in this order. The text beside them stays chalk. */
    val series: List<Color>,
)

private fun colors(vararg hex: Long) = hex.map { Color(0xFF000000 or it) }
private val onDark = colors(0x3F97F0, 0xE76624, 0x00A888, 0xD28E05, 0xE24D8B, 0x0AAC23, 0x9887EF, 0xC9785A)

/** The names are the ones the web app uses. */
val skins: Map<String, Skin> = mapOf(
    "loft" to Skin(
        light = false, floor = Color(0xFF14343B), deep = Color(0xFF102A30), panel = Color(0xFF1B424A), sheet = Color(0xFF1B424A), chart = Color(0xFF17393F),
        line = Color(0xFF2B5A62), edge = Color(0xFF7E9A9A), chalk = Color(0xFFF3ECDC), quiet = Color(0xFFAEC0BD),
        duck = Color(0xFFFFD84D), onDuck = Color(0xFF14343B), look = Color(0xFFFFD84D), button = Color(0xFFFFD84D), onButton = Color(0xFF14343B),
        up = Color(0xFF6FE3B0), down = Color(0xFFFF8674), weakening = Color(0xFFD8BD7F), recovering = Color(0xFF8CC4DC), series = onDark,
    ),
    "white" to Skin(
        light = true, floor = Color(0xFFFFFFFF), deep = Color(0xFFF6F6F6), panel = Color(0xFFF4F4F4), sheet = Color(0xFFFFFFFF), chart = Color(0xFFFFFFFF),
        line = Color(0xFFDEDEDE), edge = Color(0xFF858585), chalk = Color(0xFF161616), quiet = Color(0xFF595959),
        duck = Color(0xFFF7C325), onDuck = Color(0xFF161616), look = Color(0xFF8A5A00), button = Color(0xFF161616), onButton = Color(0xFFFFFFFF),
        up = Color(0xFF0B7A4A), down = Color(0xFFC5301F), weakening = Color(0xFF8A6200), recovering = Color(0xFF1F6C93),
        series = colors(0x2A78D6, 0xEB6834, 0x17A072, 0xC98500, 0xD55181, 0x188038, 0x7A6AE0, 0xA8583A),
    ),
    "black" to Skin(
        light = false, floor = Color(0xFF000000), deep = Color(0xFF0F0F0F), panel = Color(0xFF171717), sheet = Color(0xFF141414), chart = Color(0xFF0A0A0A),
        line = Color(0xFF2B2B2B), edge = Color(0xFF7A7A7A), chalk = Color(0xFFF2F2F2), quiet = Color(0xFFA8A8A8),
        duck = Color(0xFFFFD84D), onDuck = Color(0xFF161616), look = Color(0xFFFFD84D), button = Color(0xFFF2F2F2), onButton = Color(0xFF0A0A0A),
        up = Color(0xFF5FD6A2), down = Color(0xFFFF8674), weakening = Color(0xFFD9BB74), recovering = Color(0xFF86C1DA), series = onDark,
    ),
)

/** Which colours to use: the one that was chosen, or white by day and black at night when the phone decides. */
fun skinOf(theme: String, dark: Boolean): Skin = skins[if (theme == "device") (if (dark) "black" else "white") else theme] ?: skins.getValue("loft")

/** The colours in use. Reading one while drawing is enough to be drawn again when they change. */
object Loft {
    var skin: Skin by mutableStateOf(skins.getValue("loft"))

    /** Only the figures: no ducks, no curve, no tiles, no motion. */
    var simple: Boolean by mutableStateOf(false)

    val floor get() = skin.floor
    val deep get() = skin.deep
    val panel get() = skin.panel
    val sheet get() = skin.sheet
    val chart get() = skin.chart
    val line get() = skin.line
    val edge get() = skin.edge
    val chalk get() = skin.chalk
    val quiet get() = skin.quiet

    /** Only for what needs your eyes: unread, slipping, your turn. */
    val duck get() = skin.duck
    val onDuck get() = skin.onDuck
    val look get() = skin.look
    val button get() = skin.button
    val onButton get() = skin.onButton
    val up get() = skin.up
    val down get() = skin.down
    val weakening get() = skin.weakening
    val recovering get() = skin.recovering
    val series get() = skin.series

    fun trend(state: String) = when (state) {
        "up" -> up
        "weakening" -> weakening
        "recovering" -> recovering
        "down" -> down
        else -> edge
    }

    /** The colour of a number; it always carries its own sign too. */
    fun way(v: Double?, least: Double = 0.05) = when {
        v == null || kotlin.math.abs(v) < least -> quiet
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
    private val wide = TextStyle(fontFamily = Title, fontWeight = FontWeight.W600, fontSize = 28.sp, lineHeight = 32.sp)
    private val plain = wide.copy(fontFamily = Body, fontSize = 23.sp, lineHeight = 28.sp)
    private val wideHeading = wide.copy(fontSize = 20.sp, lineHeight = 25.sp)
    private val plainHeading = plain.copy(fontSize = 18.sp, lineHeight = 23.sp)
    private val wideName = wide.copy(fontSize = 17.sp, lineHeight = 21.sp)
    private val plainName = plain.copy(fontSize = 16.sp, lineHeight = 21.sp)
    val title get() = if (Loft.simple) plain else wide
    val heading get() = if (Loft.simple) plainHeading else wideHeading
    val name get() = if (Loft.simple) plainName else wideName
    val body = TextStyle(fontFamily = Body, fontWeight = FontWeight.W400, fontSize = 16.sp, lineHeight = 23.sp, fontFeatureSettings = TABULAR)
    val strong = body.copy(fontWeight = FontWeight.W600)
    val small = body.copy(fontSize = 14.sp, lineHeight = 19.sp)
    val label = small.copy(fontWeight = FontWeight.W600)
    val tiny = body.copy(fontSize = 12.5.sp, lineHeight = 16.sp)
    private val widePrice = TextStyle(fontFamily = Price, fontWeight = FontWeight.W600, fontSize = 36.sp, lineHeight = 40.sp, fontFeatureSettings = TABULAR)
    private val plainPrice = widePrice.copy(fontFamily = Body, fontSize = 28.sp, lineHeight = 33.sp)
    private val wideFigure = widePrice.copy(fontSize = 19.sp, lineHeight = 23.sp)
    private val plainFigure = plainPrice.copy(fontSize = 16.sp, lineHeight = 21.sp)
    val bigPrice get() = if (Loft.simple) plainPrice else widePrice
    val price get() = if (Loft.simple) plainFigure else wideFigure
    val code = TextStyle(fontFamily = FontFamily.Monospace, fontSize = 13.sp, lineHeight = 19.sp)
}

/** [theme] is loft, white, black or device. */
@Composable
fun LoftTheme(theme: String, simple: Boolean, content: @Composable () -> Unit) {
    val skin = skinOf(theme, isSystemInDarkTheme())
    if (Loft.skin !== skin) Loft.skin = skin
    if (Loft.simple != simple) Loft.simple = simple
    val base = if (skin.light) lightColorScheme() else darkColorScheme()
    val colors = base.copy(
        primary = skin.button, onPrimary = skin.onButton, primaryContainer = skin.line, onPrimaryContainer = skin.chalk, secondary = skin.chalk, onSecondary = skin.floor,
        secondaryContainer = skin.line, onSecondaryContainer = skin.chalk, tertiary = skin.chalk, onTertiary = skin.floor,
        background = skin.floor, onBackground = skin.chalk, surface = skin.floor, onSurface = skin.chalk, surfaceTint = skin.floor,
        onSurfaceVariant = skin.quiet, surfaceVariant = skin.panel, surfaceContainer = skin.panel, surfaceContainerLow = skin.panel, surfaceContainerLowest = skin.floor,
        surfaceContainerHigh = skin.sheet, surfaceContainerHighest = skin.panel, outline = skin.edge, outlineVariant = skin.line,
        error = skin.down, onError = skin.floor,
    )
    val type = Typography(bodyLarge = Type.body, bodyMedium = Type.body, bodySmall = Type.small, labelLarge = Type.strong, titleLarge = Type.heading)
    MaterialTheme(colorScheme = colors, typography = type, content = content)
}
