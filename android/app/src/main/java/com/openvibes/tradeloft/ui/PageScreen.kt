package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Fact
import com.openvibes.tradeloft.data.Page
import com.openvibes.tradeloft.data.latest
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus
import kotlinx.serialization.json.put

@Composable
fun PageScreen(model: Model, ref: String) {
    val got = loadKept(model, ref, on = setOf("page")) { it.page(ref) }
    val p = got.value?.page
    var menu by remember { mutableStateOf(false) }
    var filing by remember { mutableStateOf(false) }
    Column {
        Header(p?.let { Words.pageKind(it.kind) } ?: "Page", model::back) {
            if (p != null) {
                IconBtn(Icons.Edit, "Edit", { model.open(Place.Write(p.slug)) })
                IconBtn(Icons.More, "More", { menu = true })
            }
        }
        Pull(got) {
            ScrollPage {
                CopyLine(got, "Read at")
                Waiting(got)
                if (p != null) PageBody(model, p)
            }
        }
    }
    if (p == null) return
    if (menu) PageMenu(model, p, { menu = false }) { filing = true }
    if (filing) FileSheet(model, p) { filing = false }
}

@Composable
private fun PageBody(model: Model, p: Page) {
    val browse = rememberBrowser(model)
    Text(p.title, style = Type.title, modifier = Modifier.semantics { heading() })
    val changed = if (p.version > 1) "version ${p.version}" else ""
    Hint(listOf("By ${p.by}", Times.ago(p.updatedAt), changed, p.collections.joinToString(", ") { "in ${it.name}" }).filter { it.isNotBlank() }.joinToString(", "), Modifier.padding(top = 4.dp))
    if (p.isDraft) DraftBar(p.by) { model.act("Kept") { it.editPage(p.slug) { put("status", "kept") } } }
    Prose(model, p.body)
    Facts(model, p.facts)
    if (p.sources.isNotEmpty()) {
        SectionTitle("Sources")
        p.sources.forEach { s ->
            OpenRow(s.title.ifBlank { s.url }, s.url.substringAfter("://").substringBefore('/'), if (Links.isWeb(s.url)) ({ browse(s.url) }) else null, Icons.Globe)
            Line()
        }
    }
    if (p.stocks.isNotEmpty()) {
        SectionTitle("About")
        p.stocks.forEach { s ->
            OpenRow(s.name.ifBlank { s.symbol }, s.id.replace(":", " "), { model.open(Place.Stock(s.id)) })
            Line()
        }
    }
    if (p.versions.size > 1) {
        SectionTitle("Versions")
        p.versions.sortedByDescending { it.version }.forEach { v ->
            val now = v.version == p.version
            OpenRow(
                if (now) "Version ${v.version}, this one" else "Version ${v.version}", listOf(v.by, Times.ago(v.at), v.note).filter { it.isNotBlank() }.joinToString(", "),
                if (now) null else ({ model.open(Place.OldVersion(p.slug, v.version)) }), Icons.History,
            )
            Line()
        }
    }
}

/** The numbers a page rests on, each with how far it was checked. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Facts(model: Model, facts: List<Fact>) {
    if (facts.isEmpty()) return
    val browse = rememberBrowser(model)
    SectionTitle("Numbers in it")
    facts.forEach { f ->
        Column(Modifier.fillMaxWidth().padding(vertical = 9.dp)) {
            Text(realMinus(f.text), style = Type.body)
            FlowRow(Modifier.padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.Center) {
                Tag(
                    Words.mark(f.mark),
                    when (f.mark) {
                        "checked" -> Loft.up
                        "differs" -> Loft.down
                        else -> Loft.edge
                    },
                    Modifier.align(Alignment.CenterVertically),
                )
                val ours = f.oursNumber
                Hint(if (f.mark == "differs" && ours != null) "Tradeloft has ${Money.num(ours)}" else Words.markMeans(f.mark), Modifier.align(Alignment.CenterVertically))
                if (Links.isWeb(f.url)) TextLink("Source", { browse(f.url) })
            }
        }
        Line()
    }
}

@Composable
private fun PageMenu(model: Model, p: Page, close: () -> Unit, file: () -> Unit) {
    Sheet(p.title, close) {
        Column {
            MenuRow("Put in a collection") { close(); file() }
            MenuRow("Ask an agent about it") { close(); model.open(Place.Ask(p.stocks, "Read the page “${p.title}” (${p.slug}) and ")) }
            MenuRow("Remove it", look = Look.Danger) {
                close()
                model.askThen("Remove this page?", "You can undo it.", "Remove it") {
                    model.back()
                    model.actWithUndo("Page removed") { it.remove("pages", p.id) }
                }
            }
        }
    }
}

@Composable
private fun FileSheet(model: Model, p: Page, close: () -> Unit) {
    val got = load(model) { it.collections() }
    Sheet("Collections it is in", close) {
        Waiting(got)
        Column {
            got.value?.forEach { c ->
                val on = p.collections.any { it.id == c.id }
                Tick(on, c.name) {
                    close()
                    if (on) model.act("Out of ${c.name}") { it.takeOut(c.slug, "page", "${p.id}") } else model.act("In ${c.name}") { it.putIn(c.slug, "page", "${p.id}") }
                }
            }
        }
        if (got.value?.isEmpty() == true) Hint("There are no collections yet. Make one under Research.")
    }
}

@Composable
fun OldVersionScreen(model: Model, ref: String, version: Int) {
    val got = load(model, ref, version) { it.oldPage(ref, version) }
    Column {
        Header("Version $version", model::back)
        ScrollPage {
            CopyLine(got)
            Waiting(got)
            got.value?.let { v ->
                Text(v.title, style = Type.title)
                Hint(listOf(v.by, Times.ago(v.at), v.note).filter { it.isNotBlank() }.joinToString(", "), Modifier.padding(top = 4.dp))
                Prose(model, v.body)
                Facts(model, v.facts)
                Btn("Bring this version back", {
                    model.act("Version $version is back", then = { model.close(Place.OldVersion(ref, version)) }) { api ->
                        api.editPage(ref) {
                            put("title", v.title)
                            put("body", v.body)
                            put("note", "Back to version $version")
                        }
                    }
                }, Modifier.fillMaxWidth().padding(top = 24.dp))
            }
        }
    }
}

/** A new page when [ref] is null, otherwise a change to that one. */
@Composable
fun WriteScreen(model: Model, ref: String?) {
    val got = load(model, ref) { api -> ref?.let { r -> api.page(r).latest().page } }
    // What was opened stays the base, so a change made elsewhere meanwhile is noticed instead of overwritten.
    var base by rememberSaveable { mutableStateOf(0) }
    var title by rememberSaveable { mutableStateOf("") }
    var body by rememberSaveable { mutableStateOf("") }
    var kind by rememberSaveable { mutableStateOf("note") }
    var note by rememberSaveable { mutableStateOf("") }
    val p = got.value
    if (p != null && base == 0) {
        base = p.version
        title = p.title
        body = p.body
    }
    val touched = if (ref == null) title.isNotBlank() || body.isNotBlank() else p != null && (title != p.title || body != p.body)
    fun leave() {
        if (touched) model.askThen("Leave without saving?", "What you wrote here is lost.", "Leave", model::back) else model.back()
    }
    androidx.activity.compose.BackHandler(enabled = touched, onBack = ::leave)
    Column {
        Header(if (ref == null) "A new page" else "Edit the page", ::leave)
        ScrollPage {
            if (ref != null && p == null) Waiting(got)
            else Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Field(title, { title = it }, "Title")
                if (ref == null) Choice("Kind", listOf("note" to "Note", "thesis" to "Thesis: why I'd own it", "report" to "Report"), kind, { kind = it })
                Field(body, { body = it }, "Text", lines = 12)
                Hint("Markdown works. A line of its own like {{chart HAL 1Y}}, {{compare HAL, BEL}}, {{horizons HAL}}, {{evidence HAL}} or {{stock HAL}} is drawn from live data.")
                if (ref != null) Field(note, { note = it }, "What changed, if you like")
                Submit(model, "Save", "Saved", title.isNotBlank() && touched, { model.close(Place.Write(ref)) }) { api ->
                    if (ref == null) {
                        val made = api.addPage {
                            put("title", title.trim())
                            put("body", body)
                            put("kind", kind)
                        }
                        model.open(Place.Read(made.slug))
                    } else {
                        api.editPage(ref) {
                            put("title", title.trim())
                            put("body", body)
                            put("note", note.trim())
                            put("base_version", base)
                        }
                    }
                }
            }
        }
    }
}
