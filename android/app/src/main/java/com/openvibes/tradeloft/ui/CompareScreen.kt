package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Api
import com.openvibes.tradeloft.data.Cell
import com.openvibes.tradeloft.data.Compared
import com.openvibes.tradeloft.data.Comparison
import com.openvibes.tradeloft.data.StockRef
import com.openvibes.tradeloft.data.strings
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

private fun refs(d: Compared) = d.items.map { StockRef(it.id, it.symbol, it.name) }

private fun names(d: Compared) = d.items.map { Words.label(it.instrument) }

private fun askAbout(d: Compared) = Place.Ask(
    refs(d),
    "Compare ${Words.list(names(d))}. Which is worth its price for the next five years, and what would prove that wrong? " +
        "Answer the same questions for each and save the comparison.",
)

/** Two to five stocks side by side, not saved yet. */
@Composable
fun CompareScreen(model: Model, ids: List<String>) {
    var chosen by rememberSaveable { mutableStateOf(ids) }
    var span by rememberSaveable { mutableStateOf("1Y") }
    var adding by remember { mutableStateOf(false) }
    var saving by remember { mutableStateOf(false) }
    val got = load(model, "compare", chosen, span) { api -> if (chosen.size < 2) null else api.compare(chosen, span) }
    val d = got.value
    Column {
        Header("Compare", model::back) {
            if (chosen.size < MOST_COMPARED) IconBtn(Icons.Add, "Add a stock", { adding = true })
        }
        ScrollPage {
            if (chosen.size < 2) {
                Empty("Add ${if (chosen.isEmpty()) "two stocks" else "one more"}", "Two to five stocks fit side by side here.") { Btn("Add a stock", { adding = true }, look = Look.Main) }
            } else {
                Waiting(got)
                CopyLine(got)
                if (d != null) {
                    SideBySide(model, d, span, { span = it }) { chosen = chosen - it }
                    SectionTitle("Keep it")
                    Hint("Save it to write down a question, your answers and what you make of it.", Modifier.padding(bottom = 10.dp))
                    Btn("Save this comparison", { saving = true }, Modifier.fillMaxWidth(), Look.Main)
                    Btn("Ask an agent about them", { model.open(askAbout(d)) }, Modifier.fillMaxWidth().padding(top = 8.dp))
                }
            }
        }
    }
    if (adding) StockPicker(model, "Add to the comparison", { adding = false }) { if (it.id !in chosen) chosen = chosen + it.id }
    if (saving && d != null) {
        SaveSheet(model, "Save this comparison", names(d).joinToString(", "), "", "", { saving = false }) { api, name, question, verdict, collection ->
            val saved = api.saveComparison(buildJsonObject {
                put("stocks", strings(d.items.map { it.id }))
                put("name", name)
                put("question", question)
                put("verdict", verdict)
                put("collection", collection)
            })
            model.close(Place.Compare(ids))
            model.open(Place.Saved(saved.id))
        }
    }
}

@Composable
fun SavedComparison(model: Model, id: Int) {
    var span by rememberSaveable { mutableStateOf("1Y") }
    var editing by remember { mutableStateOf(false) }
    var asking by remember { mutableStateOf<String?>(null) }
    var menu by remember { mutableStateOf(false) }
    val got = loadKept(model, id, span, on = setOf("comparison")) { it.comparison(id, span) }
    val c = got.value?.comparison
    Column {
        Header(c?.name ?: "Comparison", model::back) { if (c != null) IconBtn(Icons.More, "More", { menu = true }) }
        Pull(got) {
            ScrollPage {
                CopyLine(got)
                Waiting(got)
                if (c != null) {
                    if (c.status == "draft") DraftBar(c.by) { model.act("Kept") { it.keepComparison(c.id) } }
                    Verdict(c)
                    c.live?.let { SideBySide(model, it, span, { s -> span = s }) }
                    Answers(model, c) { asking = it }
                    c.live?.let { d -> Btn("Ask an agent about them", { model.open(askAbout(d)) }, Modifier.fillMaxWidth().padding(top = 22.dp)) }
                }
            }
        }
    }
    if (c == null) return
    if (menu) {
        Sheet(c.name, { menu = false }) {
            Column {
                MenuRow("Edit the name, question and verdict") { menu = false; editing = true }
                MenuRow("Remove it", look = Look.Danger) {
                    menu = false
                    model.askThen("Remove this comparison?", "You can undo it.", "Remove it") {
                        model.back()
                        model.actWithUndo("Comparison removed") { it.remove("comparisons", c.id) }
                    }
                }
            }
        }
    }
    if (editing) {
        SaveSheet(model, "Edit the comparison", c.name, c.question, c.verdict, { editing = false }, isNew = false) { api, name, question, verdict, _ ->
            api.editComparison(c.id, buildJsonObject {
                put("name", name)
                put("question", question)
                put("verdict", verdict)
            })
        }
    }
    asking?.let { q -> AnswerSheet(model, c, q) { asking = null } }
}

@Composable
private fun Verdict(c: Comparison) {
    if (c.question.isNotBlank()) Text(c.question, style = Type.body, modifier = Modifier.padding(top = 4.dp))
    val chosen = c.picks.entries.mapNotNull { (h, id) -> c.stocks.firstOrNull { it.id == id }?.let { "${it.symbol} for ${Words.horizon(h)}" } }
    if (c.verdict.isNotBlank() || chosen.isNotEmpty()) {
        Panel(Modifier.padding(top = 12.dp)) {
            if (c.verdict.isNotBlank()) Text(realMinus(c.verdict), style = Type.body)
            if (chosen.isNotEmpty()) Text("Chosen: ${Words.list(chosen)}.", style = Type.small, modifier = Modifier.padding(top = 6.dp))
            Hint(listOf(c.verdictBy ?: c.by, Times.ago(c.updatedAt)).filter { it.isNotBlank() }.joinToString(", "), Modifier.padding(top = 6.dp))
        }
    }
    val since = c.stocks.filter { it.sincePct != null }
    if (since.isNotEmpty()) Hint("Since it was saved: ${since.joinToString(", ") { "${it.symbol} ${Money.pct(it.sincePct)}" }}.", Modifier.padding(top = 10.dp, bottom = 4.dp))
}

/** The same questions put to each stock, one question at a time: a table of sentences doesn't fit a phone. */
@Composable
private fun Answers(model: Model, c: Comparison, edit: (String) -> Unit) {
    val browse = rememberBrowser(model)
    SectionTitle("The same questions for each")
    val questions = c.cells.map { it.q }.distinct()
    if (questions.isEmpty()) Hint("Ask one thing of all of them. You or an agent fills it in.", Modifier.padding(bottom = 10.dp))
    questions.forEach { q ->
        Panel(Modifier.padding(bottom = 10.dp)) {
            Text(q, style = Type.name)
            c.stocks.forEach { s ->
                val cell = c.cells.firstOrNull { it.q == q && it.id == s.id }
                Column(Modifier.padding(top = 10.dp)) {
                    Text(s.symbol.ifBlank { s.name }, style = Type.label)
                    if (cell == null) Hint("No answer yet") else Text(realMinus(cell.text), style = Type.body)
                    if (cell != null && Links.isWeb(cell.url)) TextLink("Source, found by ${cell.by}", { browse(cell.url.orEmpty()) }, color = Loft.quiet)
                    else if (cell != null) Hint(cell.by)
                }
            }
            TextLink("Change the answers", { edit(q) }, Modifier.padding(top = 4.dp))
        }
    }
    Btn("Add a question", { edit("") }, Modifier.fillMaxWidth(), icon = Icons.Add)
}

@Composable
private fun AnswerSheet(model: Model, c: Comparison, question: String, close: () -> Unit) {
    var q by rememberSaveable { mutableStateOf(question) }
    var answers by rememberSaveable { mutableStateOf(c.stocks.map { s -> c.cells.firstOrNull { it.q == question && it.id == s.id }?.text.orEmpty() }) }
    Sheet(if (question.isBlank()) "Ask the same of each" else "Change the answers", close) {
        Field(q, { q = it }, "Question", hint = "Who pays them?")
        c.stocks.forEachIndexed { i, s ->
            Field(answers.getOrElse(i) { "" }, { text -> answers = answers.mapIndexed { k, old -> if (k == i) text else old } }, s.name, lines = 2)
        }
        Submit(model, "Save", "Saved", q.isNotBlank() && answers.any { it.isNotBlank() }, close) { api ->
            val others = c.cells.filter { it.q != question || question.isBlank() }
            val these = c.stocks.mapIndexedNotNull { i, s ->
                val old = c.cells.firstOrNull { it.q == question && it.id == s.id }
                answers[i].trim().takeIf { it.isNotEmpty() }?.let { Cell(q.trim(), s.id, it, old?.url) }
            }
            api.editComparison(c.id, buildJsonObject {
                put("cells", JsonArray((others + these).map { cell ->
                    buildJsonObject {
                        put("question", cell.q)
                        put("stock", cell.id)
                        put("text", cell.text)
                        put("url", cell.url.orEmpty())
                    }
                }))
            })
        }
    }
}

@Composable
private fun SaveSheet(
    model: Model, title: String, name: String, question: String, verdict: String, close: () -> Unit, isNew: Boolean = true,
    save: suspend (Api, String, String, String, String) -> Unit,
) {
    var newName by rememberSaveable { mutableStateOf(name) }
    var newQuestion by rememberSaveable { mutableStateOf(question) }
    var newVerdict by rememberSaveable { mutableStateOf(verdict) }
    var collection by rememberSaveable { mutableStateOf("") }
    val collections = load(model) { it.collections() }.value.orEmpty()
    Sheet(title, close) {
        Field(newName, { newName = it }, "Name")
        Field(newQuestion, { newQuestion = it }, "The question it answers", hint = "Which is worth its price for five years?")
        Field(newVerdict, { newVerdict = it }, "What you make of it", lines = 4)
        if (isNew && collections.isNotEmpty()) Choice("Collection", listOf("" to "None") + collections.map { it.name to it.name }, collection, { collection = it })
        Submit(model, "Save", "Saved", newName.isNotBlank(), close) { save(it, newName.trim(), newQuestion.trim(), newVerdict.trim(), collection) }
    }
}

/** Something an agent wrote, waiting for the person to keep it. */
@Composable
fun DraftBar(by: String, keep: () -> Unit) {
    Panel(Modifier.padding(vertical = 8.dp)) {
        Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
            Dot(Loft.duck)
            Text("$by wrote this. It is a draft until you keep it.", style = Type.body, modifier = Modifier.weight(1f).padding(horizontal = 10.dp))
            Btn("Keep it", keep, look = Look.Main)
        }
    }
}

/** One saved comparison in a list. */
@Composable
fun ComparisonRow(model: Model, c: Comparison) {
    val since = c.stocks.filter { it.sincePct != null }.joinToString(", ") { "${it.symbol} ${Money.pct(it.sincePct)}" }
    val stocks = c.stocks.joinToString(", ") { it.symbol.ifBlank { it.name } }
    OpenRow(
        c.name,
        listOf(c.question, if (since.isNotBlank()) "Since then: $since" else stocks, "${if (c.status == "draft") "Draft by " else ""}${c.by}, ${Times.ago(c.updatedAt)}").filter { it.isNotBlank() }.joinToString("\n"),
        { model.open(Place.Saved(c.id)) }, attention = c.status == "draft",
    )
    Line()
}
