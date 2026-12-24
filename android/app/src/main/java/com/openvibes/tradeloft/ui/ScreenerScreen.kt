package com.openvibes.tradeloft.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Screened
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words

private val company = setOf("pe", "pb", "roe", "roce", "margin", "debt_equity", "sales_3y", "profit_3y", "yield")

private val keys = listOf(
    "return_1W" to "Return over a week, %", "return_1M" to "Return over a month, %", "return_1Y" to "Return over a year, %",
    "chance_1M" to "Odds over a month", "chance_1Y" to "Odds over a year", "from_high" to "From the 52-week high, %", "rsi" to "RSI",
    "vol_ratio" to "Volume against usual", "value_cr" to "₹ crore traded a day", "atr_pct" to "Normal day, %", "pe" to "P/E", "pb" to "P/B",
    "roe" to "Return on equity, %", "roce" to "Return on capital, %", "margin" to "Net margin, %", "debt_equity" to "Debt to equity",
    "sales_3y" to "Sales growth over 3 years, %", "profit_3y" to "Profit growth over 3 years, %", "yield" to "Dividend yield, %",
)

private val trends = listOf("up", "weakening", "recovering", "down").map { it to Words.trend(it) }

private val setups = listOf(
    "any" to "Any setup", "breakout" to "20-day breakout", "high52" to "52-week high", "flag" to "Tight flag", "pullback" to "Pullback",
    "bounce" to "Bounce", "ipo_base" to "New listing base",
)

private val ready = listOf(
    "Rising and not stretched" to mapOf("trend" to "up", "return_1M" to ">2", "rsi" to "<65"),
    "Good business, fair price" to mapOf("roe" to ">15", "debt_equity" to "<0.5", "pe" to "<30"),
    "Breaking out" to mapOf("setup" to "breakout", "vol_ratio" to ">1.3"),
    "Fallen but turning" to mapOf("trend" to "recovering", "from_high" to "<-20"),
    "Pays you to wait" to mapOf("yield" to ">2", "trend" to "up"),
)

private fun name(key: String) = when (key) {
    "trend" -> "Trend"
    "setup" -> "Setup"
    else -> keys.firstOrNull { it.first == key }?.second ?: key
}

private fun inWords(key: String, rule: String): String = when (key) {
    "trend" -> Words.trend(rule)
    "setup" -> setups.firstOrNull { it.first == rule }?.second ?: rule
    else -> (if (rule.startsWith("<")) "below " else "above ") + rule.drop(1).replace("-", "−")
}

/** Every stock against rules a person puts together. */
@Composable
fun ScreenerScreen(model: Model) {
    // Pairs, because a map can't be kept when the screen turns.
    var rules by rememberSaveable { mutableStateOf(ArrayList(ready[0].second.toList())) }
    var sort by rememberSaveable { mutableStateOf("chance_1Y") }
    var editing by remember { mutableStateOf<String?>(null) }
    val got = load(model, "screen", rules, sort) { it.screen(rules.toMap(), sort) }
    fun set(key: String, rule: String) {
        rules = ArrayList(if (rules.any { it.first == key }) rules.map { if (it.first == key) key to rule else it } else rules + (key to rule))
    }
    Column {
        Header("Your own rules", model::back)
        Pull(got) {
            ScrollPage {
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    ready.forEach { (title, set) -> Btn(title, { rules = ArrayList(set.toList()) }) }
                }
                Panel(Modifier.padding(top = 12.dp)) {
                    rules.forEach { (key, rule) ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) { OpenRow(name(key), inWords(key, rule), { editing = key }) }
                            IconBtn(Icons.Close, "Remove the rule on ${name(key)}", { rules = ArrayList(rules.filter { it.first != key }) }, Loft.quiet)
                        }
                        Line()
                    }
                    if (rules.isEmpty()) Hint("No rules, so every stock fits.")
                    TextLink("Add a rule", { editing = "" })
                }
                Choice("Best first by", keys, sort, { sort = it }, Modifier.padding(top = 14.dp, bottom = 10.dp))
                CopyLine(got)
                Waiting(got)
                got.value?.let { r ->
                    val partly = if (rules.any { it.first in company }) " Company figures are loaded for ${r.withFigures}; the rest can't match those rules yet." else ""
                    Hint("${r.count} of ${Words.plural(r.of, "stock")} fit.$partly Read ${Times.ago(r.scannedAt)}.", Modifier.padding(bottom = 6.dp))
                    if (r.items.isEmpty()) Empty("Nothing fits all of these", "Loosen a rule or take one out.")
                    val shown = (listOf(sort) + rules.map { it.first }).filter { it != "trend" && it != "setup" }.distinct().take(3)
                    r.items.forEach { ScreenedRow(model, it, shown) }
                }
            }
        }
    }
    editing?.let { key -> RuleSheet(key, rules.toMap(), { editing = null }, ::set) }
}

@Composable
private fun ScreenedRow(model: Model, x: Screened, shown: List<String>) {
    val figures = shown.mapNotNull { k -> x.figures[k]?.let { "${name(k).substringBefore(", %")}: ${Money.num(it)}${if (name(k).endsWith("%")) "%" else ""}" } }
    val found = x.setups.mapNotNull { s -> setups.firstOrNull { it.first == s }?.second }
    OpenRow(x.name.ifBlank { x.symbol }, (figures + found).joinToString(", "), { model.open(Place.Stock(x.id)) }) {
        Column(Modifier.padding(start = 10.dp).width(110.dp), horizontalAlignment = Alignment.End) {
            Text(Money.money(x.close, "INR"), style = Type.strong)
            TrendWord(x.trend)
        }
    }
    Line()
}

@Composable
private fun RuleSheet(start: String, rules: Map<String, String>, close: () -> Unit, set: (String, String) -> Unit) {
    val free = (listOf("trend", "setup") + keys.map { it.first }).filter { it !in rules }
    var key by remember { mutableStateOf(start.ifBlank { free.firstOrNull() ?: "trend" }) }
    val old = rules[key].orEmpty()
    var word by remember(key) { mutableStateOf(old.ifBlank { if (key == "setup") "any" else "up" }) }
    var side by remember(key) { mutableStateOf(if (old.startsWith("<")) "<" else ">") }
    var value by remember(key) { mutableStateOf(old.trimStart('<', '>')) }
    val number = typed(value)
    val words = key == "trend" || key == "setup"
    Sheet(if (start.isBlank()) "Add a rule" else name(start), close) {
        if (start.isBlank()) Choice("What to look at", free.map { it to name(it) }, key, { key = it })
        when (key) {
            "trend" -> Choice("Trend", trends, word, { word = it })
            "setup" -> Choice("Setup on the chart", setups, word, { word = it })
            else -> {
                Segmented(listOf(">" to "Above", "<" to "Below"), side, { side = it }, Modifier.fillMaxWidth())
                Field(value, { value = it }, "This number", keyboard = KeyboardType.Decimal)
            }
        }
        Btn("Use this rule", {
            close()
            set(key, if (words) word else side + (number ?: 0.0).toBigDecimal().stripTrailingZeros().toPlainString())
        }, Modifier.fillMaxWidth(), Look.Main, enabled = words || number != null)
    }
}
