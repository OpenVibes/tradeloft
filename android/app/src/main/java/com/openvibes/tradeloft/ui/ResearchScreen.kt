package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Api
import com.openvibes.tradeloft.data.Collection
import com.openvibes.tradeloft.data.CollectionPage
import com.openvibes.tradeloft.data.Page
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus

@Composable
fun ResearchScreen(model: Model) {
    Column {
        Header("Research", model::back) {
            IconBtn(Icons.Search, "Search", { model.open(Place.Search) })
            IconBtn(Icons.Edit, "Write a page", { model.open(Place.Write(null)) })
        }
        Segmented(
            listOf("pages" to "Pages", "comparisons" to "Compared", "collections" to "Collections", "decisions" to "Decisions"),
            model.researchPart, { model.researchPart = it }, Modifier.padding(start = Side, end = Side, bottom = 8.dp), scroll = true,
        )
        when (model.researchPart) {
            "comparisons" -> Comparisons(model)
            "collections" -> CollectionList(model)
            "decisions" -> DecisionList(model)
            else -> PageList(model)
        }
    }
}

@Composable
private fun PageList(model: Model) {
    val got = loadKept(model, on = setOf("page")) { it.pages() }
    Pull(got) {
        ScrollPage {
            CopyLine(got, "Read at")
            Waiting(got)
            val pages = got.value?.pages ?: return@ScrollPage
            if (pages.isEmpty()) Empty("Nothing written yet", "Write a page, or ask an agent a question. What it finds lands here as a draft.") { Btn("Ask an agent", { model.open(Place.Ask()) }) }
            // Drafts wait for an answer, so they come first.
            pages.sortedByDescending { it.isDraft }.forEach { PageRow(model, it) }
        }
    }
}

@Composable
private fun Comparisons(model: Model) {
    val got = load(model, on = setOf("comparison")) { it.comparisons() }
    Pull(got) {
        ScrollPage {
            CopyLine(got)
            Waiting(got)
            val all = got.value ?: return@ScrollPage
            if (all.isEmpty()) Empty("No comparisons saved", "Compare stocks from the watchlist or a stock's page, then save it.")
            all.sortedByDescending { it.status == "draft" }.forEach { ComparisonRow(model, it) }
            Btn("Compare stocks", { model.open(Place.Compare(emptyList())) }, Modifier.fillMaxWidth().padding(top = 14.dp))
        }
    }
}

@Composable
private fun CollectionList(model: Model) {
    val got = load(model) { it.collections() }
    var making by remember { mutableStateOf(false) }
    Pull(got) {
        ScrollPage {
            CopyLine(got)
            Waiting(got)
            val all = got.value ?: return@ScrollPage
            if (all.isEmpty()) Empty("No collections yet", "A collection keeps the pages, comparisons and stocks of one subject together.")
            all.forEach { CollectionRow(model, it) }
            Btn("New collection", { making = true }, Modifier.fillMaxWidth().padding(top = 14.dp), icon = Icons.Add)
        }
    }
    if (making) {
        CollectionSheet(model, "New collection", "", "", { making = false }) { api, name, about -> model.open(Place.Folder(api.newCollection(name, about).slug)) }
    }
}

@Composable
private fun DecisionList(model: Model) {
    val got = load(model) { it.decisions() }
    Pull(got) {
        ScrollPage {
            CopyLine(got)
            Waiting(got)
            val all = got.value ?: return@ScrollPage
            if (all.isEmpty()) Empty("No decisions written down", "On a stock's page, write one down. Later you see the price, the market and what you were thinking.")
            else Hint("What you decided, why, how sure you were, and what happened since.")
            all.sortedByDescending { it.due }.forEach { DecisionRow(model, it) }
        }
    }
}

@Composable
fun PageRow(model: Model, page: Page) {
    val marks = listOf(page.marks.checked to "checked", page.marks.cited to "cited", page.marks.differs to "differs", page.marks.unproven to "unproven")
        .filter { it.first > 0 }.joinToString(", ") { "${it.first} ${it.second}" }
    val who = if (page.isDraft) "Draft by ${page.by}" else "${Words.pageKind(page.kind)} by ${page.by}"
    OpenRow(
        page.title,
        listOf(
            realMinus(Words.short(page.excerpt)), listOf(who, Times.ago(page.updatedAt), stockNames(page.stocks)).filter { it.isNotBlank() }.joinToString(", "),
            if (marks.isBlank()) "" else "Numbers: $marks",
        ).filter { it.isNotBlank() }.joinToString("\n"),
        { model.open(Place.Read(page.slug)) }, attention = page.isDraft,
    )
    Line()
}

@Composable
fun CollectionRow(model: Model, c: Collection) {
    val inside = listOf(c.pages to "page", c.comparisons to "comparison", c.stocks to "stock").filter { it.first > 0 }.joinToString(", ") { Words.plural(it.first, it.second) }
    OpenRow(c.name, listOf(c.about, inside.ifBlank { "Empty" }).filter { it.isNotBlank() }.joinToString("\n"), { model.open(Place.Folder(c.slug)) })
    Line()
}

@Composable
private fun CollectionSheet(model: Model, title: String, name: String, about: String, close: () -> Unit, save: suspend (Api, String, String) -> Unit) {
    var newName by rememberSaveable { mutableStateOf(name) }
    var newAbout by rememberSaveable { mutableStateOf(about) }
    Sheet(title, close) {
        Field(newName, { newName = it }, "Name", hint = "Defence and shipbuilding")
        Field(newAbout, { newAbout = it }, "What belongs in it")
        Submit(model, "Save", "Saved", newName.isNotBlank(), close) { save(it, newName.trim(), newAbout.trim()) }
    }
}

@Composable
fun CollectionScreen(model: Model, ref: String) {
    val got = loadKept(model, ref, on = setOf("page", "comparison")) { it.collection(ref) }
    val c = got.value?.collection
    var menu by remember { mutableStateOf(false) }
    var adding by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf(false) }
    Column {
        Header(c?.name ?: "Collection", model::back) { if (c != null) IconBtn(Icons.More, "More", { menu = true }) }
        Pull(got) {
            ScrollPage {
                CopyLine(got)
                Waiting(got)
                if (c != null) CollectionBody(model, c)
            }
        }
    }
    if (c == null) return
    if (menu) CollectionMenu(model, c, { menu = false }, { adding = true }, { editing = true })
    if (adding) StockPicker(model, "Add to ${c.name}", { adding = false }) { x -> model.act("Added") { it.putIn(c.slug, "stock", x.id) } }
    if (editing) CollectionSheet(model, "Edit the collection", c.name, c.about, { editing = false }) { api, name, about -> api.editCollection(c.slug, name, about) }
}

@Composable
private fun CollectionBody(model: Model, c: CollectionPage) {
    KeepCurrent(model, remember(c) { c.stocks.map { it.id } })
    if (c.about.isNotBlank()) Hint(c.about, Modifier.padding(bottom = 6.dp))
    if (c.pages.isEmpty() && c.comparisons.isEmpty() && c.stocks.isEmpty()) Empty("Nothing in it yet", "Put pages in it from their own menu, or add stocks from the menu above.")
    c.stocks.forEach { t -> Column(Modifier.padding(bottom = 8.dp)) { WatchTile(model, t, onClick = { model.open(Place.Stock(t.id)) }) } }
    if (c.pages.isNotEmpty()) {
        SectionTitle("Pages")
        c.pages.forEach { PageRow(model, it) }
    }
    if (c.comparisons.isNotEmpty()) {
        SectionTitle("Side by side")
        c.comparisons.forEach { ComparisonRow(model, it) }
    }
}

@Composable
private fun CollectionMenu(model: Model, c: CollectionPage, close: () -> Unit, add: () -> Unit, edit: () -> Unit) {
    Sheet(c.name, close) {
        Column {
            MenuRow("Add a stock") { close(); add() }
            if (c.stocks.size > 1) MenuRow("Compare its stocks") { close(); model.open(Place.Compare(c.stocks.take(MOST_COMPARED).map { it.id })) }
            MenuRow("Rename or describe") { close(); edit() }
            c.stocks.forEach { s -> MenuRow("Take ${s.symbol.ifBlank { s.name }} out") { close(); model.act("Taken out") { it.takeOut(c.slug, "stock", s.id) } } }
            MenuRow("Remove the collection", look = Look.Danger) {
                close()
                model.askThen("Remove this collection?", "Its pages, comparisons and stocks stay. You can undo it.", "Remove it") {
                    model.back()
                    model.actWithUndo("Collection removed") { it.remove("collections", c.id) }
                }
            }
        }
    }
}
