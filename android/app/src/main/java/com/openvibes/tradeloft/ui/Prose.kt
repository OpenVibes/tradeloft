package com.openvibes.tradeloft.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.logic.Block
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Markdown
import com.openvibes.tradeloft.logic.realMinus

/** A page's Markdown, with its live blocks drawn from today's data. */
@Composable
fun Prose(model: Model, body: String) {
    val blocks = remember(body) { Markdown.blocks(body) }
    Column(Modifier.fillMaxWidth()) { blocks.forEach { Piece(model, it) } }
}

@Composable
private fun Piece(model: Model, block: Block) {
    when (block) {
        is Block.Heading -> Inline(
            model, block.text, if (block.level <= 2) Type.heading else Type.name,
            Modifier.padding(top = if (block.level <= 2) 22.dp else 16.dp, bottom = 6.dp).semantics { heading() },
        )
        is Block.Para -> Inline(model, block.text, Type.body, Modifier.padding(vertical = 6.dp))
        is Block.Item -> Row(Modifier.padding(start = (block.depth.coerceAtMost(4) * 18).dp, top = 3.dp, bottom = 3.dp)) {
            if (block.number != null) Text("${block.number}.", style = Type.body, color = Loft.quiet, modifier = Modifier.width(26.dp))
            else Box(Modifier.width(18.dp).padding(top = 9.dp)) { Box(Modifier.width(7.dp).height(2.dp).background(Loft.quiet)) }
            Inline(model, block.text, Type.body, Modifier.weight(1f))
        }
        is Block.Quote -> Row(Modifier.padding(vertical = 8.dp).height(IntrinsicSize.Min)) {
            Box(Modifier.width(2.dp).fillMaxHeight().background(Loft.edge))
            Inline(model, block.text, Type.body, Modifier.padding(start = 12.dp))
        }
        is Block.Code -> Box(Modifier.padding(vertical = 8.dp).fillMaxWidth().clip(Rounded).background(Loft.deep).horizontalScroll(rememberScrollState()).padding(12.dp)) {
            Text(block.text, style = Type.code)
        }
        is Block.Table -> Box(Modifier.padding(vertical = 10.dp)) {
            FixedTable(block.head, block.rows, numbers = false) { text, bold -> Inline(model, text, if (bold) Type.label else Type.small) }
        }
        Block.Rule -> Line(Modifier.padding(vertical = 14.dp))
        is Block.Live -> Box(Modifier.padding(vertical = 10.dp)) { LiveBlock(model, block) }
    }
}

@Composable
private fun Inline(model: Model, text: String, style: TextStyle, modifier: Modifier = Modifier) {
    val browse = rememberBrowser(model)
    val set = remember(text, Loft.skin) {
        inline(text) { link ->
            val place = Links.place(link)
            if (place != null) openPlace(model, place) else browse(link)
        }
    }
    Text(set, style = style, modifier = modifier)
}

private fun inline(text: String, open: (String) -> Unit): AnnotatedString = buildAnnotatedString {
    Markdown.spans(text).forEach { s ->
        val look = SpanStyle(
            fontWeight = if (s.bold) FontWeight.W700 else null, fontStyle = if (s.italic) FontStyle.Italic else null,
            fontFamily = if (s.code) FontFamily.Monospace else null, background = if (s.code) Loft.deep else androidx.compose.ui.graphics.Color.Unspecified,
        )
        val said = if (s.code) s.text else realMinus(s.text)
        val link = s.link
        if (link == null) withStyle(look) { append(said) }
        else withLink(LinkAnnotation.Clickable(link, TextLinkStyles(SpanStyle(textDecoration = TextDecoration.Underline))) { open(link) }) { withStyle(look) { append(said) } }
    }
}
