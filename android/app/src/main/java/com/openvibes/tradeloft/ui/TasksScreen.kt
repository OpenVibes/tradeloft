package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.AgentTask
import com.openvibes.tradeloft.data.StockRef
import com.openvibes.tradeloft.data.Worker
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus

private val agents = listOf("" to "Whoever is free", "claude" to "Claude", "codex" to "Codex", "local" to "The local model")

private fun workers(all: List<Worker>): String {
    val here = all.filter { it.here }
    if (here.isEmpty()) return "No computer with agents is connected right now, so a question waits until one is. Connect one in the web app."
    return here.joinToString(". ") { "${it.name} is connected with ${Words.list(it.agents.map(Words::agent))}" } + "."
}

@Composable
fun AskScreen(model: Model, start: Place.Ask) {
    var prompt by rememberSaveable { mutableStateOf(start.prompt) }
    var agent by rememberSaveable { mutableStateOf("") }
    var stocks by remember { mutableStateOf(start.stocks) }
    var adding by remember { mutableStateOf(false) }
    val got = load(model) { it.tasks() }
    Column {
        Header("Ask an agent", model::back)
        ScrollPage {
            Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Field(prompt, { prompt = it }, "What should they find out?", hint = "Is the order book already in the price?", lines = 5)
                Column {
                    Text("About", style = Type.label)
                    stocks.forEach { s ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(s.name.ifBlank { s.symbol }, style = Type.body, modifier = Modifier.weight(1f))
                            IconBtn(Icons.Close, "Take ${s.symbol} out", { stocks = stocks - s }, Loft.quiet)
                        }
                    }
                    Btn(if (stocks.isEmpty()) "Add a stock, if it is about one" else "Add another stock", { adding = true }, Modifier.fillMaxWidth().padding(top = 6.dp), icon = Icons.Add)
                }
                Choice("Who should do it", agents, agent, { agent = it })
                got.value?.let { Hint(workers(it.workers)) }
                Submit(model, "Send it", "Sent", prompt.trim().length >= 6, { model.close(start) }, Icons.Send) { api ->
                    val task = api.ask(prompt.trim(), stocks.map { it.id }, agent)
                    model.open(Place.Task(task.id))
                }
                Hint("They research with Tradeloft's numbers and the web, and write a draft you can keep. They can't trade.")
            }
        }
    }
    if (adding) StockPicker(model, "Which stock is it about?", { adding = false }) { x -> if (stocks.none { it.id == x.id }) stocks = stocks + StockRef(x.id, x.symbol, x.name) }
}

@Composable
fun TasksScreen(model: Model) {
    val got = load(model, on = setOf("task")) { it.tasks() }
    Column {
        Header("Questions", model::back) { IconBtn(Icons.Add, "Ask an agent", { model.open(Place.Ask()) }) }
        Pull(got) {
            ScrollPage {
                CopyLine(got)
                Waiting(got)
                got.value?.let { t ->
                    Hint(workers(t.workers))
                    if (t.tasks.isEmpty()) Empty("Nothing asked yet", "Ask a question. What the agent finds becomes a draft you can keep.")
                    t.tasks.forEach { TaskRow(model, it) }
                }
            }
        }
    }
}

@Composable
fun TaskScreen(model: Model, id: Int) {
    val got = load(model, id, on = setOf("task")) { it.task(id) }
    Column {
        Header("Question", model::back)
        Pull(got) {
            ScrollPage {
                CopyLine(got)
                Waiting(got)
                got.value?.let { TaskBody(model, it) }
            }
        }
    }
}

@Composable
private fun TaskBody(model: Model, t: AgentTask) {
    Text(t.prompt, style = Type.heading)
    val where = t.worker?.takeIf { it.isNotBlank() }?.let { " on $it" }.orEmpty()
    val word = Words.taskStatus(t.status)
    Hint(listOf(if (t.status == "queued") word else "$word, ${Words.agent(t.agent)}$where", Times.ago(t.finishedAt ?: t.startedAt ?: t.createdAt)).filter { it.isNotBlank() }.joinToString(", "), Modifier.padding(top = 4.dp))
    t.stocks.forEach { s -> TextLink(s.name.ifBlank { s.symbol }, { model.open(Place.Stock(s.id)) }) }
    if (t.notes.isNotEmpty()) {
        SectionTitle("As it goes")
        t.notes.forEach { n ->
            Row(Modifier.fillMaxWidth().padding(vertical = 5.dp)) {
                Hint(Times.at(Times.instant(n.at)), Modifier.width(84.dp).padding(end = 8.dp))
                Text(realMinus(n.text), style = Type.body, modifier = Modifier.weight(1f))
            }
        }
    }
    if (t.summary.isNotBlank()) {
        SectionTitle("What came of it")
        Prose(model, t.summary)
    }
    if (t.made.isNotEmpty()) {
        SectionTitle("Written")
        t.made.forEach { m ->
            OpenRow(m.title, Words.upper(m.kind), {
                when (m.kind) {
                    "comparison" -> model.open(Place.Saved(m.id))
                    else -> model.open(Place.Read(m.slug.ifBlank { "${m.id}" }))
                }
            }, Icons.Page)
            Line()
        }
    }
    if (t.isOpen) Btn("Stop it", { model.act("Stopped") { it.cancelTask(t.id) } }, Modifier.fillMaxWidth().padding(top = 22.dp))
    else Btn("Ask something further", { model.open(Place.Ask(t.stocks, "You looked into this before: “${t.prompt}” Now ")) }, Modifier.fillMaxWidth().padding(top = 22.dp))
}
