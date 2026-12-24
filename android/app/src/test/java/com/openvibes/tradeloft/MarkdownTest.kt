package com.openvibes.tradeloft

import com.openvibes.tradeloft.data.OnePage
import com.openvibes.tradeloft.logic.Block
import com.openvibes.tradeloft.logic.Markdown
import com.openvibes.tradeloft.logic.Span
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MarkdownTest {
    @Test fun `the sample page has its live blocks`() {
        val blocks = Markdown.blocks(sample<OnePage>("page").page.body)
        assertEquals(
            listOf(Block.Live("chart", listOf("TEJORA"), "1Y"), Block.Live("horizons", listOf("TEJORA"), "1Y"), Block.Live("evidence", listOf("TEJORA"), "1Y")),
            blocks.filterIsInstance<Block.Live>(),
        )
        assertEquals(4, blocks.count { it is Block.Heading })
        assertEquals(3, blocks.count { it is Block.Item })
    }

    @Test fun `live blocks with several stocks and a span`() {
        assertEquals(Block.Live("compare", listOf("HAL", "BEL"), "1Y"), Markdown.blocks("{{compare HAL, BEL}}").single())
        assertEquals(Block.Live("chart", listOf("NSE:M&M"), "5Y"), Markdown.blocks("  {{ chart NSE:M&M 5y }} ").single())
        assertTrue(Markdown.blocks("Text with {{chart HAL}} inside").single() is Block.Para)
    }

    @Test fun `headings, paragraphs and rules`() {
        assertEquals(
            listOf(Block.Heading(2, "Why"), Block.Para("One line that goes on."), Block.Rule, Block.Para("Next.")),
            Markdown.blocks("## Why ##\nOne line\nthat goes on.\n\n---\nNext."),
        )
    }

    @Test fun `lists keep their depth, numbers and wrapped lines`() {
        assertEquals(
            listOf(Block.Item("first goes on", 0, null), Block.Item("under it", 1, null), Block.Item("two", 0, 2)),
            Markdown.blocks("- first\n  goes on\n  - under it\n2. two"),
        )
    }

    @Test fun `tables fill short rows`() {
        val t = Markdown.blocks("| Who | How much |\n|---|---:|\n| Navy | 60% |\n| Others |").single()
        assertEquals(Block.Table(listOf("Who", "How much"), listOf(listOf("Navy", "60%"), listOf("Others", ""))), t)
    }

    @Test fun `code is left alone, even without an end`() {
        assertEquals(listOf(Block.Code("a **b**\n# c")), Markdown.blocks("```\na **b**\n# c\n```"))
        assertEquals(listOf(Block.Code("x")), Markdown.blocks("```py\nx"))
    }

    @Test fun quotes() = assertEquals(listOf(Block.Quote("said twice"), Block.Para("and so")), Markdown.blocks("> said\n> twice\nand so"))

    @Test fun `runs of text`() {
        assertEquals(
            listOf(Span("A "), Span("bold", bold = true), Span(" and "), Span("slanted", italic = true), Span(" word, "), Span("pe", code = true)),
            Markdown.spans("A **bold** and *slanted* word, `pe`"),
        )
        assertEquals(listOf(Span("the filing", link = "https://example.com/a")), Markdown.spans("[the filing](https://example.com/a)"))
        assertEquals(listOf(Span("See "), Span("https://example.com/a", link = "https://example.com/a"), Span(".")), Markdown.spans("See https://example.com/a."))
        assertEquals(listOf(Span("debt_equity and 2 * 3 * 4")), Markdown.spans("debt_equity and 2 * 3 * 4"))
    }

    @Test fun `nothing gives nothing`() {
        assertTrue(Markdown.blocks("\n \n").isEmpty())
        assertTrue(Markdown.spans("").isEmpty())
    }
}
