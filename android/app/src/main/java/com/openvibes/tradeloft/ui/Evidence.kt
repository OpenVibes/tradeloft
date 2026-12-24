package com.openvibes.tradeloft.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Duck
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** The reasons that hold the curve: add, change, remove. */
@Composable
fun DucksPart(model: Model, x: Instrument, ducks: List<Duck>) {
    var adding by remember { mutableStateOf(false) }
    var open by remember { mutableStateOf<Duck?>(null) }
    SectionTitle("Reasons that hold it in place")
    if (ducks.isEmpty()) Hint("None yet. Write one for or against, and Tradeloft can check it every day.", Modifier.padding(bottom = 8.dp))
    ducks.forEach { DuckRow(it) { open = it } }
    Btn("Add a reason", { adding = true }, Modifier.fillMaxWidth().padding(top = 10.dp), icon = Icons.Add)
    if (adding) AddDuck(model, x) { adding = false }
    open?.let { DuckSheet(model, it) { open = null } }
}

@Composable
fun DuckRow(d: Duck, onClick: (() -> Unit)? = null) {
    val color = when (d.status) {
        "slipping" -> Loft.look
        "lifted" -> Loft.edge
        else -> Loft.chalk
    }
    Row(Modifier.fillMaxWidth().then(if (onClick != null) Modifier.clickable(onClickLabel = "Change", onClick = onClick) else Modifier).padding(vertical = 10.dp)) {
        if (Loft.simple) Dot(if (d.status == "slipping") Loft.look else if (d.status == "lifted") Loft.edge else if (d.side == "against") Loft.down else Loft.up, Modifier.padding(top = 7.dp))
        else DuckMark(Modifier.padding(top = 3.dp).size(width = 27.dp, height = 18.dp), color, filled = d.side != "against")
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(realMinus(d.text), style = Type.body)
            Hint("${if (d.side == "against") "Against" else "For"}, over ${Words.horizon(d.horizon)}. ${Words.duckReading(d)}", Modifier.padding(top = 2.dp))
            d.byDate?.let { Hint("To be true by ${Times.day(it)}") }
        }
    }
    Line()
}

/** What the server can measure every day, by the names it uses. */
private val metrics = listOf(
    "" to "No, I'll judge it myself", "pe" to "P/E", "pb" to "P/B", "roe" to "Return on equity, %", "roce" to "Return on capital, %",
    "margin" to "Net margin, %", "debt_equity" to "Debt to equity", "sales_3y" to "Sales growth over 3 years, %",
    "profit_3y" to "Profit growth over 3 years, %", "sales_yoy" to "Sales on last year, latest quarter, %",
    "profit_yoy" to "Profit on last year, latest quarter, %", "yield" to "Dividend yield, %", "price" to "Price",
    "return_1M" to "Return over a month, %", "return_1Y" to "Return over a year, %", "fall_from_high" to "How far below its 52-week high, %",
    "volatility" to "Yearly volatility, %", "checks_up" to "Trend checks pointing up, of 7",
)

private val weights = listOf("1" to "Light", "2" to "Medium", "3" to "Heavy")

/** A number as people type it: "1,200.5". */
fun typed(text: String): Double? = text.trim().replace(",", "").replace("−", "-").toDoubleOrNull()

@Composable
private fun AddDuck(model: Model, x: Instrument, close: () -> Unit) {
    var text by rememberSaveable { mutableStateOf("") }
    var side by rememberSaveable { mutableStateOf("for") }
    var horizon by rememberSaveable { mutableStateOf("1Y") }
    var weight by rememberSaveable { mutableStateOf("2") }
    var metric by rememberSaveable { mutableStateOf("") }
    var op by rememberSaveable { mutableStateOf(">") }
    var value by rememberSaveable { mutableStateOf("") }
    var url by rememberSaveable { mutableStateOf("") }
    val number = typed(value)
    Sheet("A reason on ${Words.label(x)}", close) {
        Field(text, { text = it }, "The reason, in one line", hint = "Earns more than 20% on its owners' money", lines = 2)
        Segmented(listOf("for" to "For it", "against" to "Against it"), side, { side = it }, Modifier.fillMaxWidth())
        Choice("It matters over", Words.horizons.map { it to Words.upper(Words.horizon(it)) }, horizon, { horizon = it })
        Text("Weight", style = Type.label)
        Segmented(weights, weight, { weight = it }, Modifier.fillMaxWidth())
        Choice("Can Tradeloft measure it?", metrics, metric, { metric = it })
        if (metric.isNotEmpty()) {
            Segmented(listOf(">" to "Must stay above", "<" to "Must stay below"), op, { op = it }, Modifier.fillMaxWidth())
            Field(value, { value = it }, "This number", keyboard = KeyboardType.Decimal)
            Hint("Tradeloft checks it every day and tells you when it stops being true.")
        }
        Field(url, { url = it }, "Link to the source, if there is one", hint = "https://", keyboard = KeyboardType.Uri)
        Submit(model, "Add the reason", "Reason added", text.trim().length >= 4 && (metric.isEmpty() || number != null), close) { api ->
            api.addDuck(buildJsonObject {
                put("stock", x.id)
                put("text", text.trim())
                put("side", side)
                put("horizon", horizon)
                put("weight", weight.toInt())
                if (metric.isNotEmpty()) {
                    put("metric", metric)
                    put("op", op)
                    put("value", number)
                }
                if (url.isNotBlank()) put("url", url.trim())
            })
        }
    }
}

@Composable
private fun DuckSheet(model: Model, d: Duck, close: () -> Unit) {
    var text by remember(d.n) { mutableStateOf(d.text) }
    var weight by remember(d.n) { mutableStateOf("${d.weight}") }
    var status by remember(d.n) { mutableStateOf(d.status) }
    var value by remember(d.n) { mutableStateOf(d.value?.let { it.toBigDecimal().stripTrailingZeros().toPlainString() }.orEmpty()) }
    val number = typed(value)
    val browse = rememberBrowser(model)
    Sheet("Change this reason", close) {
        Field(text, { text = it }, "The reason, in one line", lines = 2)
        if (d.measured) {
            Field(value, { value = it }, "${Words.upper(d.metricName.orEmpty())} must stay ${if (d.op == "<") "below" else "above"}", keyboard = KeyboardType.Decimal)
            Hint(Words.duckReading(d))
        } else {
            Choice("How it stands", listOf("open" to "Not judged yet", "holding" to "Still true", "slipping" to "Slipping", "lifted" to "No longer true"), status, { status = it })
        }
        Text("Weight", style = Type.label)
        Segmented(weights, weight, { weight = it }, Modifier.fillMaxWidth())
        if (Links.isWeb(d.url)) TextLink("Open the source", { browse(d.url) })
        Hint("Written by ${d.by}")
        Submit(model, "Save", "Saved", text.trim().length >= 4 && (!d.measured || number != null), close) { api ->
            api.editDuck(d.n) {
                put("text", text.trim())
                put("weight", weight.toInt())
                if (d.measured) put("value", number) else if (status != d.status) put("status", status)
            }
        }
        Btn("Remove it", {
            close()
            model.actWithUndo("Reason removed") { it.remove("ducks", d.n) }
        }, Modifier.fillMaxWidth(), Look.Danger)
    }
}
