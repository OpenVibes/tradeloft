@file:OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class, androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.openvibes.tradeloft.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Icon
import androidx.compose.material3.SwipeToDismissBox
import androidx.compose.material3.SwipeToDismissBoxValue
import androidx.compose.material3.Text
import androidx.compose.material3.rememberSwipeToDismissBoxState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.StockList
import com.openvibes.tradeloft.data.Tile
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus

/** Compare fits this many side by side on a phone. */
const val MOST_COMPARED = 5

@Composable
fun WatchlistScreen(model: Model) {
    val lists = loadKept(model, on = setOf("follow")) { it.lists() }
    var chosen by remember { mutableIntStateOf(model.app.store.list) }
    val all = lists.value?.lists.orEmpty()
    val here = all.firstOrNull { it.id == chosen } ?: all.firstOrNull()
    var picking by rememberSaveable { mutableStateOf(false) }
    var picked by rememberSaveable { mutableStateOf(listOf<String>()) }
    var adding by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(start = 6.dp, end = 4.dp, top = 6.dp, bottom = 4.dp).defaultMinSize(minHeight = 52.dp), verticalAlignment = Alignment.CenterVertically) {
            Row(
                Modifier.weight(1f).clip(Rounded).clickable(enabled = here != null, onClickLabel = "Choose a list", role = Role.DropdownList) { menu = true }
                    .defaultMinSize(minHeight = 48.dp).padding(horizontal = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(here?.name ?: "Watchlist", style = Type.title, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false).semantics { heading() })
                Spacer(Modifier.width(6.dp))
                Icon(Icons.Down, null, tint = Loft.quiet)
            }
            IconBtn(if (picking) Icons.Close else Icons.Sliders, if (picking) "Stop choosing" else "Choose stocks to compare", {
                picking = !picking
                picked = emptyList()
            })
            if (here != null) IconBtn(Icons.Add, "Add a stock", { adding = true })
        }
        if (here != null) {
            Box(Modifier.weight(1f)) {
                ListBody(model, here, picking, picked) { id ->
                    picked = if (id in picked) picked - id else if (picked.size < MOST_COMPARED) picked + id else picked.also { model.say("Five at a time is the most a phone can show.") }
                }
            }
            if (picking) {
                Row(Modifier.fillMaxWidth().background(Loft.deep).padding(horizontal = Side, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(if (picked.size < 2) "Tap two to five stocks" else "${picked.size} chosen", style = Type.body, modifier = Modifier.weight(1f))
                    Btn("Compare", {
                        val ids = picked
                        picking = false
                        picked = emptyList()
                        model.open(Place.Compare(ids))
                    }, look = Look.Main, enabled = picked.size >= 2)
                }
            }
        } else {
            Waiting(lists, Modifier.padding(horizontal = Side))
        }
    }
    if (adding && here != null) {
        StockPicker(model, "Add to ${here.name}", { adding = false }) { x -> model.act("${Words.label(x)} is on ${here.name}") { it.follow(x.id, here.id) } }
    }
    if (menu && here != null) {
        ListMenu(model, all, here, { menu = false }) {
            chosen = it
            model.app.store.list = it
        }
    }
}

@Composable
private fun ListMenu(model: Model, all: List<StockList>, here: StockList, close: () -> Unit, choose: (Int) -> Unit) {
    var naming by remember { mutableStateOf<String?>(null) }
    var name by remember { mutableStateOf("") }
    Sheet(if (naming == null) "Lists" else naming.orEmpty(), close) {
        if (naming != null) {
            val renaming = naming != NEW
            Field(name, { name = it }, "Name", hint = "Dividend payers")
            Submit(model, "Save", if (renaming) "Renamed" else "List made", name.isNotBlank(), close) {
                if (renaming) it.renameList(here.id, name.trim()) else choose(it.newList(name.trim()).id)
            }
        } else {
            Column {
                all.forEach { l ->
                    MenuRow("${l.name}, ${Words.plural(l.count, "stock")}", chosen = l.id == here.id) {
                        close()
                        choose(l.id)
                    }
                }
                Line(Modifier.padding(vertical = 6.dp))
                MenuRow(NEW) { name = ""; naming = NEW }
                MenuRow("Rename ${here.name}") { name = here.name; naming = "Rename ${here.name}" }
                if (all.size > 1) {
                    MenuRow("Remove ${here.name}", look = Look.Danger) {
                        close()
                        model.askThen("Remove the list ${here.name}?", "Its stocks stay on your other lists.", "Remove it") { model.actWithUndo("${here.name} removed") { it.dropList(here.id) } }
                    }
                }
            }
        }
    }
}

private const val NEW = "New list"

@Composable
private fun ListBody(model: Model, list: StockList, picking: Boolean, picked: List<String>, pick: (String) -> Unit) {
    val page = loadKept(model, list.id, on = setOf("follow", "close")) { it.list(list.id) }
    var sort by remember { mutableStateOf(model.app.store.sort) }
    var noting by remember { mutableStateOf<Tile?>(null) }
    var menuFor by remember { mutableStateOf<Tile?>(null) }
    val items = page.value?.items.orEmpty()
    KeepCurrent(model, remember(items) { items.map { it.id } })
    // Sorted by the prices that were read, so that tiles don't change places while someone reads them.
    val shown = remember(items, sort) {
        when (sort) {
            "name" -> items.sortedBy { it.name.lowercase() }
            "trend" -> items.sortedBy { Words.trendOrder(it.trend?.state ?: "none") }
            else -> items.sortedByDescending { it.quote?.pct ?: -1e9 }
        }
    }
    fun remove(t: Tile) = model.actWithUndo("${Words.label(t.instrument)} is off ${list.name}") { it.unfollow(t.id, list.id) }

    Pull(page) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = Side, end = Side, bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(if (Loft.simple) 0.dp else 8.dp)) {
            item(key = "top") {
                Column {
                    page.value?.session?.let { SessionLine(it) }
                    page.value?.takeIf { it.items.isNotEmpty() }?.let { p ->
                        val rose = p.items.count { (it.quote?.pct ?: 0.0) >= 0.05 }
                        val fell = p.items.count { (it.quote?.pct ?: 0.0) <= -0.05 }
                        Hint("$rose up, $fell down ${p.`when`}".trim())
                    }
                    CopyLine(page)
                    if (items.size > 1) {
                        Segmented(listOf("move" to "Move", "trend" to "Trend", "name" to "Name"), sort, {
                            sort = it
                            model.app.store.sort = it
                        }, Modifier.fillMaxWidth().padding(vertical = 6.dp))
                    }
                    Waiting(page)
                    if (page.value != null && items.isEmpty()) Empty("${list.name} is empty", "Add a stock with the plus above, by name or symbol.")
                }
            }
            items(shown, key = { it.id }) { t ->
                val tile = @Composable {
                    Column {
                        WatchTile(
                            model, t, picking, t.id in picked,
                            onClick = { if (picking) pick(t.id) else model.open(Place.Stock(t.id)) },
                            onLong = { menuFor = t },
                            actions = listOf(
                                CustomAccessibilityAction("Remove from ${list.name}") { remove(t); true },
                                CustomAccessibilityAction("Write a note") { noting = t; true },
                            ),
                        )
                    }
                }
                if (picking) tile() else SwipeAway(Modifier.animateItem(), { remove(t) }, tile)
            }
        }
    }
    menuFor?.let { t ->
        Sheet(t.name, { menuFor = null }) {
            Column {
                MenuRow(if (t.note.isBlank()) "Write a note" else "Change the note") { menuFor = null; noting = t }
                MenuRow("Ask an agent about it") { menuFor = null; model.open(Place.Ask(listOf(com.openvibes.tradeloft.data.StockRef(t.id, t.symbol, t.name)))) }
                MenuRow("Remove from ${list.name}", look = Look.Danger) { menuFor = null; remove(t) }
            }
        }
    }
    noting?.let { t ->
        var text by remember(t.id) { mutableStateOf(t.note) }
        Sheet("Note on ${t.name}", { noting = null }) {
            Field(text, { text = it }, "Why it is on this list", lines = 3)
            Submit(model, "Save", "Note saved", true, { noting = null }) { it.noteOn(list.id, t.id, text.trim()) }
        }
    }
}

@Composable
private fun SwipeAway(modifier: Modifier, remove: () -> Unit, content: @Composable () -> Unit) {
    val state = rememberSwipeToDismissBoxState(
        confirmValueChange = {
            // The tile springs back and leaves when the server has let go of it, so a refusal needs no repair.
            if (it == SwipeToDismissBoxValue.EndToStart) remove()
            false
        },
        positionalThreshold = { it * 0.4f },
    )
    SwipeToDismissBox(
        state, modifier = modifier, enableDismissFromStartToEnd = false,
        backgroundContent = {
            Box(Modifier.fillMaxSize().clip(Rounded).background(Loft.deep).padding(horizontal = 18.dp), contentAlignment = Alignment.CenterEnd) {
                if (state.dismissDirection == SwipeToDismissBoxValue.EndToStart) Text("Remove", style = Type.label, color = Loft.down)
            }
        },
    ) { content() }
}

@Composable
fun WatchTile(
    model: Model, t: Tile, picking: Boolean = false, picked: Boolean = false, onClick: () -> Unit, onLong: (() -> Unit)? = null,
    actions: List<CustomAccessibilityAction> = emptyList(),
) {
    Column(
        // In the simple look a tile is a row: no paper of its own, no line of three months.
        Modifier.fillMaxWidth().then(
            if (Loft.simple) Modifier.background(Loft.floor)
            else Modifier.clip(Rounded).background(Loft.panel).border(if (picked) 2.dp else 1.dp, if (picked) Loft.chalk else Loft.line, Rounded),
        )
            .combinedClickable(onLongClickLabel = "More", onLongClick = onLong, onClick = onClick)
            .semantics(mergeDescendants = true) {
                customActions = actions
                if (picking) selected = picked
            }
            .padding(horizontal = if (Loft.simple) 0.dp else 13.dp, vertical = if (Loft.simple) 9.dp else 13.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (picking) {
                Box(
                    Modifier.size(22.dp).clip(androidx.compose.foundation.shape.CircleShape).background(if (picked) Loft.chalk else Loft.deep)
                        .border(1.5.dp, if (picked) Loft.chalk else Loft.edge, androidx.compose.foundation.shape.CircleShape),
                    contentAlignment = Alignment.Center,
                ) { if (picked) Icon(Icons.Check, null, Modifier.size(15.dp), tint = Loft.floor) }
                Spacer(Modifier.width(12.dp))
            }
            Column(Modifier.weight(1f)) {
                Text(Words.label(t.instrument), style = Type.name, maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (t.name != Words.label(t.instrument)) Text(t.name, style = Type.small, color = Loft.quiet, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Spacer(Modifier.width(8.dp))
            if (!Loft.simple) Spark(t.spark, Modifier.width(66.dp).height(32.dp), Loft.quiet)
            Spacer(Modifier.width(10.dp))
            Column(horizontalAlignment = Alignment.End) {
                PriceText(model, t.instrument, t.quote)
                ChangeText(model, t.id, t.quote)
            }
        }
        Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            TrendWord(t.trend?.state ?: "none", t.trend?.word.orEmpty(), modifier = Modifier.weight(1f))
            t.next?.let { Hint("${Words.upper(it.kind.ifBlank { it.title })} ${Times.ahead(it.d)}", Modifier.padding(start = 10.dp)) }
        }
        if (t.note.isNotBlank()) Text(realMinus(t.note), style = Type.small, color = Loft.quiet, modifier = Modifier.padding(top = 5.dp))
    }
    if (Loft.simple) Line()
}
