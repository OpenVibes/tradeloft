package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import com.openvibes.tradeloft.data.StockRef
import com.openvibes.tradeloft.data.Watch
import com.openvibes.tradeloft.data.WatchKind
import com.openvibes.tradeloft.data.strings
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put

private val loudness = listOf("2" to "Ring", "1" to "Quietly", "0" to "Daily note only")

/** An agent run costs time and money, so those watches start at a quarter of an hour. */
private fun intervals(kind: String, now: Int): List<Pair<String, String>> =
    (Words.intervals.filter { kind != "agent" || it >= 15 } + now).distinct().sorted().map { "$it" to Words.upper(Words.every(it)) }

@Composable
fun WatchesScreen(model: Model) {
    val got = load(model, on = setOf("alert")) { it.watches() }
    var adding by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf<Watch?>(null) }
    Column {
        Header("Watches", model::back) { IconBtn(Icons.Add, "New watch", { adding = true }) }
        Pull(got) {
            ScrollPage {
                Hint("Tradeloft looks at these by itself, as often as you say, also while this phone is off.")
                CopyLine(got)
                Waiting(got)
                val all = got.value
                if (all?.isEmpty() == true) Empty("Nothing is being watched", "Add a watch with the plus above, or from a stock's page.")
                all?.forEach { w ->
                    WatchRow(model, w) { editing = w }
                    Line()
                }
            }
        }
    }
    if (adding) WatchSheet(model, emptyList()) { adding = false }
    editing?.let { EditWatch(model, it) { editing = null } }
}

@Composable
private fun WatchRow(model: Model, w: Watch, edit: () -> Unit) {
    val seen = w.lastNote.ifBlank { if (w.lastAt != null) "Last looked ${Times.ago(w.lastAt)}" else "Not looked yet" }
    val told = if (w.fired > 0) ", told you ${Words.plural(w.fired, "time")}" else ""
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            OpenRow(
                w.name.ifBlank { w.kindName },
                "${w.targetNames.joinToString(", ")}. ${Words.rule(w)}\n${Words.upper(Words.every(w.everyMinutes))}. ${Words.loud(w.loud)}\n${realMinus(seen)}$told",
                edit,
            )
        }
        Toggle(w.on, w.name.ifBlank { w.kindName }) { on -> model.act(if (on) "Watching again" else "Paused") { it.editWatch(w.id) { put("on", on) } } }
    }
}

@Composable
private fun EditWatch(model: Model, w: Watch, close: () -> Unit) {
    var every by remember(w.id) { mutableStateOf("${w.everyMinutes}") }
    var loud by remember(w.id) { mutableStateOf("${w.loud}") }
    Sheet(w.name.ifBlank { w.kindName }, close) {
        Choice("How often to look", intervals(w.kind, w.everyMinutes), every, { every = it })
        Segmented(loudness, loud, { loud = it }, Modifier.fillMaxWidth())
        Submit(model, "Save", "Saved", true, close) { api ->
            api.editWatch(w.id) {
                put("every_minutes", every.toInt())
                put("loud", loud.toInt())
            }
        }
        Btn("Remove it", {
            close()
            model.actWithUndo("Watch removed") { it.dropWatch(w.id) }
        }, Modifier.fillMaxWidth(), Look.Danger)
    }
}

/** A new watch on [stocks], or, when there are none, on everything followed, or on everything [owned]. */
@Composable
fun WatchSheet(model: Model, stocks: List<StockRef>, owned: Boolean = false, start: String = "trend", prompt: String = "", every: Int? = null, close: () -> Unit) {
    val guide = load(model) { it.guide() }
    var about by remember { mutableStateOf(stocks) }
    var own by remember { mutableStateOf(owned) }
    var picking by remember { mutableStateOf(false) }
    if (picking) {
        StockPicker(model, "Watch which one?", { picking = false }) { about = listOf(StockRef(it.id, it.symbol, it.name)) }
        return
    }
    Sheet(if (about.isEmpty()) (if (own) "Watch everything you own" else "Watch everything you follow") else "Watch ${about.joinToString(", ") { it.name.ifBlank { it.symbol } }}", close) {
        Waiting(guide)
        val kinds = guide.value?.watchKinds.orEmpty()
        if (kinds.isNotEmpty()) {
            if (stocks.isEmpty() && !owned) {
                Column {
                    if (about.isEmpty()) TextLink("Watch one stock instead", { picking = true })
                    if (about.isNotEmpty() || own) TextLink("Watch everything you follow instead", { about = emptyList(); own = false })
                    if (about.isNotEmpty() || !own) TextLink("Watch only what you own instead", { about = emptyList(); own = true })
                }
            }
            WatchForm(model, about, own && about.isEmpty(), start, prompt, every, kinds, close)
        }
    }
}

@Composable
private fun WatchForm(model: Model, about: List<StockRef>, own: Boolean, start: String, ask: String, often: Int?, all: Map<String, WatchKind>, close: () -> Unit) {
    // A price level needs one stock; what moves abroad isn't about an Indian company itself.
    val abroad = about.all { it.id.startsWith("DRV:") || it.id.startsWith("IDX:") }
    val kinds = all.filterKeys { (it != "price" || about.size == 1) && (it != "driver" || abroad && !own) }
    var picked by remember { mutableStateOf(start) }
    val kind = if (picked in kinds) picked else kinds.keys.first()
    val spec = kinds.getValue(kind)
    fun first(key: String) = (spec.rule[key] as? JsonPrimitive)?.doubleOrNull?.let { it.toBigDecimal().stripTrailingZeros().toPlainString() }.orEmpty()
    var number by remember(kind) { mutableStateOf(first(numberOf(kind)?.first.orEmpty())) }
    var op by remember(kind) { mutableStateOf("below") }
    var badOnly by remember(kind) { mutableStateOf(false) }
    var prompt by remember(kind) { mutableStateOf(if (kind == start) ask else "") }
    var every by remember(kind) { mutableStateOf("${often?.takeIf { kind == start } ?: spec.every}") }
    var loud by remember(kind) { mutableStateOf(if (kind == "price" || kind == "trend") "2" else "1") }
    val typed = typed(number)
    val field = numberOf(kind)

    Choice("Tell me when", kinds.map { (id, k) -> id to k.name }, kind, { picked = it })
    if (spec.about.isNotBlank()) Hint("${spec.about}.")
    if (kind == "price") {
        Segmented(listOf("below" to "Falls below", "above" to "Rises above"), op, { op = it }, Modifier.fillMaxWidth())
        about.singleOrNull()?.let { s -> model.quote(s.id, null)?.let { Hint("Now ${Money.num(it.price, 2)}") } }
    }
    if (field != null) Field(number, { number = it }, field.second, keyboard = KeyboardType.Decimal)
    if (kind == "news") Tick(badOnly, "Only bad news") { badOnly = it }
    if (kind == "agent") Field(prompt, { prompt = it }, "What should it find out each time?", hint = "What changed in this business this week?", lines = 3)
    Choice("How often to look", intervals(kind, often ?: spec.every), every, { every = it })
    Segmented(loudness, loud, { loud = it }, Modifier.fillMaxWidth())
    Submit(model, "Watch it", "Watching", (field == null || (typed ?: 0.0) > 0) && (kind != "agent" || prompt.trim().length >= 6), close) { api ->
        val rule = JsonObject(spec.rule + buildJsonObject {
            if (field != null) put(field.first, typed)
            if (kind == "price") put("op", op)
            if (kind == "news") put("bad_only", badOnly)
            if (kind == "agent") put("prompt", prompt.trim())
        })
        api.addWatch(buildJsonObject {
            put("kind", kind)
            put("targets", strings(about.map { it.id }.ifEmpty { listOf(if (own) "portfolio" else "all") }))
            put("rule", rule)
            put("every_minutes", every.toInt())
            put("loud", loud.toInt())
        })
    }
}

/** The one number a kind of watch asks for, and its name on the form. */
private fun numberOf(kind: String): Pair<String, String>? = when (kind) {
    "price" -> "value" to "This price"
    "move" -> "pct" to "At least this many percent in a day"
    "odd_move" -> "times" to "Times its usual day"
    "volume" -> "times" to "Times its usual volume"
    "results" -> "days" to "Days before"
    "driver" -> "pct" to "At least this many percent within a week"
    else -> null
}
