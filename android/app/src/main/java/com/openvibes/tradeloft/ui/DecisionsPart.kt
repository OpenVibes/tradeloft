package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Decision
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlin.math.roundToInt

@Composable
fun DecisionsPart(model: Model, x: Instrument, decisions: List<Decision>) {
    var writing by remember { mutableStateOf(false) }
    SectionTitle("Your decisions")
    if (decisions.isEmpty()) Hint("None written down yet.", Modifier.padding(bottom = 8.dp))
    decisions.forEach { DecisionRow(model, it, named = false) }
    Btn("Write one down", { writing = true }, Modifier.fillMaxWidth().padding(top = 10.dp), icon = Icons.Edit)
    if (writing) DecideSheet(model, x) { writing = false }
}

@Composable
fun DecisionRow(model: Model, d: Decision, named: Boolean = true) {
    var learning by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth().padding(vertical = 10.dp)) {
        Text("${Words.call(d.call)}${if (named) ": ${d.name}" else ""} at ${Money.num(d.price, 2)}, ${Times.day(d.at)}", style = Type.strong)
        Text(d.reason, style = Type.body, modifier = Modifier.padding(top = 2.dp))
        Hint("Since then ${Money.pct(d.sincePct)}, the market ${Money.pct(d.marketPct)}. ${d.sure} in 100 sure, for ${Words.horizon(d.horizon)}. By ${d.by}.", Modifier.padding(top = 2.dp))
        if (d.wrongIf.isNotBlank()) Hint("Wrong if: ${d.wrongIf}", Modifier.padding(top = 2.dp))
        if (d.lesson.isNotBlank()) Text("Lesson: ${d.lesson}", style = Type.small, modifier = Modifier.padding(top = 4.dp))
        else if (d.due) Tag("Time to look back", Loft.duck, Modifier.padding(top = 6.dp))
        Row {
            if (d.lesson.isBlank()) TextLink("Write what you learned", { learning = true }, Modifier.weight(1f))
            else Spacer(Modifier.weight(1f))
            TextLink("Remove", { model.actWithUndo("Decision removed") { it.remove("decisions", d.n) } }, color = Loft.quiet)
        }
    }
    Line()
    if (learning) {
        var text by rememberSaveable { mutableStateOf("") }
        Sheet("What did you learn?", { learning = false }) {
            Field(text, { text = it }, "In a sentence", hint = "Cheap against its own past isn't a reason.", lines = 3)
            Submit(model, "Save", "Saved", text.isNotBlank(), { learning = false }) { it.lesson(d.n, text.trim()) }
        }
    }
}

@Composable
private fun DecideSheet(model: Model, x: Instrument, close: () -> Unit) {
    var call by rememberSaveable { mutableStateOf("wait") }
    var horizon by rememberSaveable { mutableStateOf("1M") }
    var reason by rememberSaveable { mutableStateOf("") }
    var wrong by rememberSaveable { mutableStateOf("") }
    var sure by rememberSaveable { mutableFloatStateOf(60f) }
    Sheet("A decision on ${Words.label(x)}", close) {
        Hint("For yourself, later. Today's price is kept beside it, and what happened since.")
        Segmented(listOf("buy", "wait", "skip", "hold", "sell").map { it to Words.call(it) }, call, { call = it }, Modifier.fillMaxWidth())
        Choice("Looking at", Words.horizons.map { it to Words.upper(Words.horizon(it)) }, horizon, { horizon = it })
        Field(reason, { reason = it }, "Because", lines = 3)
        Field(wrong, { wrong = it }, "I'd be wrong if", hint = "Orders fall for two quarters")
        LabelledSlider("How sure:", sure, 50f..99f, "${sure.roundToInt()} in 100") { sure = it }
        Submit(model, "Write it down", "Written down", reason.trim().length >= 8, close) { api ->
            api.decide(buildJsonObject {
                put("stock", x.id)
                put("call", call)
                put("horizon", horizon)
                put("reason", reason.trim())
                put("sure", sure.roundToInt())
                put("wrong_if", wrong.trim())
            })
        }
    }
}
