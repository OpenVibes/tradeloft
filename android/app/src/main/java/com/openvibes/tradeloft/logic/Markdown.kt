package com.openvibes.tradeloft.logic

/** A page's body, cut into what the screen draws. */
sealed interface Block {
    data class Heading(val level: Int, val text: String) : Block
    data class Para(val text: String) : Block
    data class Item(val text: String, val depth: Int, val number: Int?) : Block
    data class Quote(val text: String) : Block
    data class Code(val text: String) : Block
    data class Table(val head: List<String>, val rows: List<List<String>>) : Block
    data object Rule : Block

    /** `{{chart HAL 1Y}}`: drawn from today's data. */
    data class Live(val kind: String, val stocks: List<String>, val span: String) : Block
}

/** A run of text and how it is set. */
data class Span(val text: String, val bold: Boolean = false, val italic: Boolean = false, val code: Boolean = false, val link: String? = null)

object Markdown {
    private val heading = Regex("^(#{1,6})\\s+(.*?)\\s*#*$")
    private val bullet = Regex("^(\\s*)[-*+]\\s+(.*)$")
    private val numbered = Regex("^(\\s*)(\\d{1,4})[.)]\\s+(.*)$")
    private val rule = Regex("^\\s*([-*_])(\\s*\\1){2,}\\s*$")
    private val live = Regex("^\\s*\\{\\{\\s*(\\w+)\\s+(.+?)\\s*\\}\\}\\s*$")
    private val divider = Regex("^\\s*\\|?\\s*:?-{2,}:?\\s*(\\|\\s*:?-{2,}:?\\s*)*\\|?\\s*$")
    private val spans = setOf("1D", "1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y")

    fun blocks(body: String): List<Block> {
        val out = mutableListOf<Block>()
        val para = StringBuilder()
        fun flush() {
            if (para.isNotBlank()) out += Block.Para(para.toString().trim())
            para.clear()
        }

        val lines = body.replace("\r\n", "\n").split('\n')
        var i = 0
        while (i < lines.size) {
            val line = lines[i]
            val found = live.find(line)
            when {
                line.trimStart().startsWith("```") -> {
                    flush()
                    val code = mutableListOf<String>()
                    i++
                    while (i < lines.size && !lines[i].trimStart().startsWith("```")) code += lines[i++]
                    out += Block.Code(code.joinToString("\n"))
                }
                line.isBlank() -> flush()
                found != null -> {
                    flush()
                    out += liveBlock(found.groupValues[1].lowercase(), found.groupValues[2])
                }
                heading.matches(line) -> {
                    flush()
                    val (marks, text) = heading.find(line)!!.destructured
                    out += Block.Heading(marks.length, text)
                }
                rule.matches(line) -> {
                    flush()
                    out += Block.Rule
                }
                line.trimStart().startsWith(">") -> {
                    flush()
                    val quote = mutableListOf<String>()
                    while (i < lines.size && lines[i].trimStart().startsWith(">")) quote += lines[i++].trimStart().removePrefix(">").trim()
                    out += Block.Quote(quote.joinToString(" ").trim())
                    i--
                }
                line.contains('|') && i + 1 < lines.size && divider.matches(lines[i + 1]) -> {
                    flush()
                    val head = cells(line)
                    val rows = mutableListOf<List<String>>()
                    i += 2
                    while (i < lines.size && lines[i].contains('|')) rows += cells(lines[i++]).let { row -> List(head.size) { row.getOrElse(it) { "" } } }
                    out += Block.Table(head, rows)
                    i--
                }
                bullet.matches(line) -> {
                    flush()
                    val (space, text) = bullet.find(line)!!.destructured
                    out += Block.Item(text, space.length / 2, null)
                }
                numbered.matches(line) -> {
                    flush()
                    val (space, n, text) = numbered.find(line)!!.destructured
                    out += Block.Item(text, space.length / 2, n.toInt())
                }
                // An indented line under a list item belongs to it.
                para.isEmpty() && line.startsWith("  ") && out.lastOrNull() is Block.Item && lines[i - 1].isNotBlank() -> {
                    val item = out.removeAt(out.lastIndex) as Block.Item
                    out += item.copy(text = item.text + " " + line.trim())
                }
                else -> para.append(line.trim()).append(' ')
            }
            i++
        }
        flush()
        return out
    }

    private fun liveBlock(kind: String, rest: String): Block {
        val words = rest.split(',', ' ').map { it.trim() }.filter { it.isNotEmpty() }
        val span = words.lastOrNull()?.uppercase()?.takeIf { it in spans && words.size > 1 }
        return Block.Live(kind, if (span != null) words.dropLast(1) else words, span ?: "1Y")
    }

    private fun cells(line: String): List<String> = line.trim().removePrefix("|").removeSuffix("|").split('|').map { it.trim() }

    private val inline = Regex(
        "`([^`]+)`" +
            "|\\[([^\\]]+)]\\(([^)\\s]+)[^)]*\\)" +
            "|\\*\\*(.+?)\\*\\*|__(.+?)__" +
            "|\\*([^*\\s][^*]*)\\*|(?<![\\w])_([^_]+)_(?![\\w])" +
            "|(https?://[^\\s<>()]+[^\\s<>().,;:!?])",
    )

    fun spans(text: String): List<Span> = spans(text, Span(""))

    private fun spans(text: String, base: Span): List<Span> {
        val out = mutableListOf<Span>()
        var from = 0
        for (m in inline.findAll(text)) {
            if (m.range.first > from) out += base.copy(text = plain(text.substring(from, m.range.first)))
            val g = m.groupValues
            when {
                g[1].isNotEmpty() -> out += base.copy(text = g[1], code = true)
                g[2].isNotEmpty() -> out += spans(g[2], base.copy(link = g[3]))
                g[4].isNotEmpty() || g[5].isNotEmpty() -> out += spans(g[4] + g[5], base.copy(bold = true))
                g[6].isNotEmpty() || g[7].isNotEmpty() -> out += spans(g[6] + g[7], base.copy(italic = true))
                else -> out += base.copy(text = g[8], link = base.link ?: g[8])
            }
            from = m.range.last + 1
        }
        if (from < text.length) out += base.copy(text = plain(text.substring(from)))
        return out
    }

    private fun plain(text: String) = text.replace(Regex("\\\\([\\\\`*_{}\\[\\]()#+\\-.!|])"), "$1")
}
