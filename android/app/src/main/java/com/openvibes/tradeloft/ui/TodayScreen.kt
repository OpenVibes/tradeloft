package com.openvibes.tradeloft.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.AgentTask
import com.openvibes.tradeloft.data.Driver
import com.openvibes.tradeloft.data.MarketSession
import com.openvibes.tradeloft.data.StockRef
import com.openvibes.tradeloft.data.Tile
import com.openvibes.tradeloft.data.Today
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus

@Composable
fun TodayScreen(model: Model) {
    val today = loadKept(model, on = setOf("news", "alert", "read", "task", "page", "close", "portfolio")) { it.today() }
    Column {
        Header("Today") {
            IconBtn(Icons.Search, "Search", { model.open(Place.Search) })
            AlertsBell(model)
        }
        Pull(today) {
            ScrollPage {
                CopyLine(today)
                Waiting(today)
                today.value?.let { TodayBody(model, it) }
            }
        }
    }
}

@Composable
private fun AlertsBell(model: Model) {
    val n = model.unread
    Box(Modifier.size(48.dp).semantics(mergeDescendants = true) { contentDescription = if (n > 0) "Alerts, $n unread" else "Alerts" }) {
        IconBtn(Icons.Bell, "", { model.open(Place.Alerts) })
        if (n > 0) {
            Text(
                if (n > 99) "99+" else "$n", style = Type.tiny, color = Loft.onDuck, maxLines = 1,
                modifier = Modifier.align(Alignment.TopEnd).padding(top = 3.dp, end = 2.dp)
                    .background(Loft.duck, CircleShape).padding(horizontal = 5.dp),
            )
        }
    }
}

@Composable
fun SessionLine(session: MarketSession) {
    val next = Times.instant(session.nextOpen)?.takeIf { session.state != "open" }?.let { ". Opens ${Times.at(it)}" }.orEmpty()
    if (session.label.isNotBlank()) Hint(session.label + next)
}

@Composable
fun Tape(model: Model, tiles: List<Tile>) {
    KeepCurrent(model, remember(tiles) { tiles.map { it.id } })
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp), contentPadding = PaddingValues(vertical = 14.dp)) {
        items(tiles, key = { it.id }) { t ->
            Panel(Modifier.width(154.dp), onClick = { model.open(Place.Stock(t.id)) }, pad = 11.dp) {
                Text(t.name, style = Type.small, color = Loft.quiet, maxLines = 1, overflow = TextOverflow.Ellipsis)
                PriceText(model, t.instrument, t.quote)
                ChangeText(model, t.id, t.quote)
            }
        }
    }
}

@Composable
private fun ColumnScope.TodayBody(model: Model, t: Today) {
    SessionLine(t.session)
    if (t.regime.text.isNotBlank()) Text(realMinus(t.regime.text), style = Type.body, modifier = Modifier.padding(top = 4.dp))
    if (t.tape.isNotEmpty()) Tape(model, t.tape)
    t.portfolio?.let { OwnCard(model, it) }

    val changes = t.turns.size + t.moved.size + t.news.size + t.alerts.size + t.drafts.size + t.slipping.size
    val since = Times.at(Times.instant(t.since))
    Text(
        if (changes == 0) "Nothing changed since $since." else "${Words.plural(changes, "thing")} changed since $since",
        style = Type.heading, modifier = Modifier.padding(top = 4.dp),
    )

    if (t.alerts.isNotEmpty() || t.slipping.isNotEmpty() || t.drafts.isNotEmpty()) NeedsYou(model, t)

    if (t.turns.isNotEmpty()) {
        SectionTitle("Trends that turned")
        t.turns.forEach { x ->
            Column(Modifier.fillMaxWidth().clickable { model.open(Place.Stock(x.id)) }.padding(vertical = 10.dp)) {
                Text(x.name.ifBlank { x.symbol }, style = Type.strong)
                TrendWord(x.state, x.word, modifier = Modifier.padding(top = 3.dp))
                Hint("Was ${Words.lower(Words.trend(x.was))} until ${Times.day(x.d)}", Modifier.padding(top = 2.dp))
            }
            Line()
        }
    }

    if (t.moved.isNotEmpty()) {
        SectionTitle("Moved more than usual")
        KeepCurrent(model, remember(t.moved) { t.moved.map { it.id } })
        t.moved.forEach { MovedRow(model, it) }
    }

    if (t.news.isNotEmpty()) {
        SectionTitle("News and filings")
        t.news.forEach { StoryRow(model, it) }
    }

    val abroad = t.drivers.mapNotNull(::abroadLine)
    if (abroad.isNotEmpty()) {
        SectionTitle("From abroad")
        abroad.forEach { (driver, text) ->
            Column(Modifier.fillMaxWidth().clickable { model.open(Place.Stock(driver.id)) }.padding(vertical = 10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(driver.name, style = Type.strong, modifier = Modifier.weight(1f))
                    Change(driver.weekPct, after = " in a week")
                }
                Text(text, style = Type.small, modifier = Modifier.padding(top = 2.dp))
            }
            Line()
        }
        Hint("Averages over five years of weeks. One week can go the other way.", Modifier.padding(top = 8.dp))
    }

    if (t.tasks.isNotEmpty()) {
        SectionTitle("Agents at work")
        t.tasks.forEach { TaskRow(model, it) }
    }

    if (t.coming.isNotEmpty()) {
        SectionTitle("Dates ahead")
        t.coming.forEach { e ->
            OpenRow(e.name.ifBlank { e.symbol }, e.title, { model.open(Place.Stock(e.id)) }) { Hint(Times.ahead(e.d), Modifier.padding(start = 10.dp)) }
            Line()
        }
    }

    Row(Modifier.fillMaxWidth().padding(top = 30.dp), verticalAlignment = Alignment.CenterVertically) {
        if (!Loft.simple) {
            DuckMark(Modifier.size(width = 30.dp, height = 20.dp), Loft.quiet)
            Spacer(Modifier.width(12.dp))
        }
        Text(Words.quiet(t.following, t.quiet), style = Type.body, color = Loft.quiet)
    }
}

@Composable
private fun NeedsYou(model: Model, t: Today) {
    SectionTitle("Needs your eyes")
    t.alerts.forEach { a ->
        OpenRow(realMinus(a.title), Times.ago(a.at), {
            model.readAlert(a.n)
            openPlace(model, Links.place(a))
        }, attention = true)
        Line()
    }
    t.slipping.forEach { d ->
        val what = if (d.status == "slipping") "is slipping" else "is no longer true"
        OpenRow("${d.symbol.ifBlank { d.id.substringAfter(':') }}: “${d.text}” $what", Words.duckReading(d), { model.open(Place.Stock(d.id)) }, attention = true)
        Line()
    }
    t.drafts.forEach { d ->
        OpenRow(d.title, "A draft by ${d.by}, ${Times.ago(d.at)}", { model.open(Place.Read(d.slug)) }, attention = true)
        Line()
    }
}

/** Like [Model.go], but the way back leads here. */
fun openPlace(model: Model, where: String) {
    val rest = where.substringAfter(':', "")
    when (where.substringBefore(':')) {
        "stock" -> model.open(Place.Stock(rest))
        "page" -> model.open(Place.Read(rest))
        "task" -> rest.toIntOrNull()?.let { model.open(Place.Task(it)) }
        "comparison" -> rest.toIntOrNull()?.let { model.open(Place.Saved(it)) }
        "collection" -> model.open(Place.Folder(rest))
        "market" -> model.open(Place.Market)
        "research" -> model.open(Place.Research)
        "watches" -> model.open(Place.Watches)
        "alerts" -> model.open(Place.Alerts)
        else -> model.go(where)
    }
}

@Composable
private fun MovedRow(model: Model, x: Tile) {
    Column(Modifier.fillMaxWidth().clickable { model.open(Place.Stock(x.id)) }.padding(vertical = 10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(x.symbol.ifBlank { x.name }, style = Type.name, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Hint(x.name)
            }
            if (!Loft.simple) Spark(x.spark, Modifier.width(76.dp).height(30.dp), Loft.quiet)
            Spacer(Modifier.width(12.dp))
            ChangeText(model, x.id, x.quote, Type.price)
        }
        Text(realMinus(x.text), style = Type.small, modifier = Modifier.padding(top = 4.dp))
        x.times?.let { Hint("${Money.num(it)} times a normal day", Modifier.padding(top = 2.dp)) }
    }
    Line()
}

private fun abroadLine(d: Driver): Pair<Driver, String>? {
    val hits = d.links.filter { it.direct && it.usualPct != null }.sortedByDescending { kotlin.math.abs(it.usualPct ?: 0.0) }.take(3)
    if (hits.isEmpty()) return null
    return d to "In a week like this: " + hits.joinToString(", ") { "${it.name} usually ${Money.pct(it.usualPct)}" } + "."
}

@Composable
fun TaskRow(model: Model, task: AgentTask) {
    val note = when (task.status) {
        "queued" -> Words.taskStatus("queued")
        "working" -> task.notes.lastOrNull()?.text ?: "${Words.agent(task.agent)} has started"
        else -> task.summary.ifBlank { Words.taskStatus(task.status) }
    }
    Column(Modifier.fillMaxWidth().clickable { model.open(Place.Task(task.id)) }.padding(vertical = 10.dp)) {
        Text(task.prompt, style = Type.strong, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Text(realMinus(note), style = Type.small, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 2.dp))
        Hint(listOf(Words.taskStatus(task.status).takeIf { it != note }, stockNames(task.stocks), Times.ago(task.createdAt)).filterNot { it.isNullOrBlank() }.joinToString(", "), Modifier.padding(top = 2.dp))
    }
    Line()
}

fun stockNames(stocks: List<StockRef>, most: Int = 3): String =
    stocks.take(most).joinToString(", ") { it.symbol.ifBlank { it.name } } + if (stocks.size > most) " and ${stocks.size - most} more" else ""
