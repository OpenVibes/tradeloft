package com.openvibes.tradeloft.ui

import android.content.ActivityNotFoundException
import android.content.Intent
import android.provider.Settings
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import com.openvibes.tradeloft.BuildConfig
import com.openvibes.tradeloft.data.Provider
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.service.LiveService

@Composable
fun SettingsScreen(model: Model) {
    Column {
        Header("Settings", model::back)
        ScrollPage {
            Appearance(model)
            Notifications(model)
            Sources(model)
            Account(model)
            About(model)
        }
    }
}

private val themes = listOf(
    "loft" to ("Loft" to "Deep teal, as a drawing floor at night"),
    "white" to ("White" to "Plain paper"),
    "black" to ("Black" to "Plain black, easy on the eyes and the battery"),
    "device" to ("Like this phone" to "White by day, black when it goes dark"),
)

@Composable
private fun Appearance(model: Model) {
    SectionTitle("Appearance")
    Hint("Kept on this phone. The web app has a setting of its own.", Modifier.padding(bottom = 6.dp))
    Column(Modifier.selectableGroup()) {
        themes.forEach { (id, words) ->
            val on = model.theme == id
            Row(
                Modifier.fillMaxWidth().selectable(selected = on, role = Role.RadioButton) { model.wear(id) }.defaultMinSize(minHeight = 64.dp).padding(vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Row(Modifier.size(width = 76.dp, height = 46.dp).clip(Rounded).border(if (on) 2.dp else 1.dp, if (on) Loft.chalk else Loft.line, Rounded)) {
                    (if (id == "device") listOf("white", "black") else listOf(id)).forEach { Swatch(skins.getValue(it), Modifier.weight(1f)) }
                }
                Column(Modifier.weight(1f).padding(start = 14.dp)) {
                    Text(words.first, style = Type.strong)
                    Hint(words.second)
                }
                if (on) Icon(Icons.Check, null, tint = Loft.chalk)
            }
        }
    }
    Row(Modifier.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f).padding(end = 12.dp)) {
            Text("Simple look", style = Type.strong)
            Hint("Only the figures: smaller headings, rows in place of tiles, no ducks, no curve and no motion. It works with every colour.")
        }
        Toggle(model.simple, "Simple look", model::simplify)
    }
}

/** A price line on its own paper. */
@Composable
private fun Swatch(skin: Skin, modifier: Modifier) {
    Canvas(modifier.fillMaxHeight().background(skin.floor)) {
        val points = listOf(0.12f to 0.72f, 0.34f to 0.52f, 0.52f to 0.6f, 0.88f to 0.26f).map { (x, y) -> Offset(size.width * x, size.height * y) }
        points.zipWithNext().forEach { (a, b) -> drawLine(skin.chalk, a, b, 2.dp.toPx(), StrokeCap.Round) }
        drawCircle(skin.up, 3.5.dp.toPx(), points.last())
    }
}

@Composable
private fun Notifications(model: Model) {
    val context = LocalContext.current
    var allowed by remember { mutableStateOf(model.app.notifier.allowed()) }
    var live by remember { mutableStateOf(model.app.store.live) }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { allowed = model.app.notifier.allowed() }
    fun settings() {
        try {
            context.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName))
        } catch (_: ActivityNotFoundException) {
            model.say("Open Android's settings and look for Tradeloft under notifications.")
        }
    }
    SectionTitle("Notifications")
    if (!allowed) {
        Panel(Modifier.padding(bottom = 10.dp)) {
            Text("Android doesn't let Tradeloft notify you, so a watch can't ring this phone.", style = Type.body)
            Btn("Allow it", ::settings, Modifier.padding(top = 10.dp), Look.Main)
        }
    }
    Hint("This phone looks for alerts about every 15 minutes. There is no push service in between.")
    Row(Modifier.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f).padding(end = 12.dp)) {
            Text("Live", style = Type.strong)
            Hint("Looks every 15 seconds while it is on. It uses more battery and keeps a small notification in the bar.")
        }
        Toggle(live, "Live alerts") {
            live = it
            model.app.store.live = it
            LiveService.sync(context, it)
        }
    }
    TextLink("Sounds and kinds of notification", ::settings)
}

private fun state(p: Provider): String = when (p.state) {
    "working" -> "Working"
    "ready" -> "Ready"
    "needs key" -> "Needs a key"
    "trouble" -> "Trouble"
    "off" -> "Off"
    else -> Words.upper(p.state)
}

@Composable
private fun Sources(model: Model) {
    val got = load(model) { it.providers() }
    var all by rememberSaveable { mutableStateOf(false) }
    SectionTitle("Data sources")
    Hint("Only their state is shown here. Keys are added in the web app, under Settings.", Modifier.padding(bottom = 4.dp))
    CopyLine(got)
    Waiting(got)
    val sources = got.value.orEmpty()
    val used = sources.filter { it.state != "needs key" && it.state != "off" }
    (if (all) sources else used).forEach { p ->
        val last = p.okAt?.let { "Last answer ${Times.ago(it)}, ${Words.plural(p.callsToday, "call")} today" }.orEmpty()
        Fact(p.name, state(p), detail = listOf(p.gives.joinToString(", "), last, p.error).filter { it.isNotBlank() }.joinToString(". "))
        Line()
    }
    if (sources.size > used.size) TextLink(if (all) "Only the ones in use" else "${sources.size - used.size} more that aren't in use", { all = !all })
}

@Composable
private fun Account(model: Model) {
    val got = load(model) { it.me() }
    var naming by remember { mutableStateOf(false) }
    var changing by remember { mutableStateOf(false) }
    val user = got.value
    SectionTitle("Account")
    Fact("Signed in as", user?.name?.ifBlank { null } ?: model.app.store.email, detail = user?.email ?: "")
    Fact("Server", model.app.store.server.substringAfter("://"))
    Column(Modifier.padding(top = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (user != null) Btn("Change your name", { naming = true }, Modifier.fillMaxWidth())
        Btn("Change the password", { changing = true }, Modifier.fillMaxWidth())
        Btn("Sign out", {
            model.askThen("Sign out?", "The copies kept on this phone are removed, and it stops looking for alerts.", "Sign out") { model.signOut() }
        }, Modifier.fillMaxWidth(), Look.Danger)
    }
    if (naming && user != null) {
        var name by remember { mutableStateOf(user.name) }
        Sheet("Your name", { naming = false }) {
            Field(name, { name = it }, "Name")
            Submit(model, "Save", "Saved", name.isNotBlank(), { naming = false }) { it.rename(name.trim()) }
        }
    }
    if (changing) {
        var current by remember { mutableStateOf("") }
        var next by remember { mutableStateOf("") }
        Sheet("Change the password", { changing = false }) {
            Field(current, { current = it }, "The one you have now", password = true)
            Field(next, { next = it }, "The new one, 10 characters or more", password = true)
            Submit(model, "Change it", "Changed. Other devices were signed out.", current.isNotEmpty() && next.length >= 10, { changing = false }) { it.changePassword(current, next) }
        }
    }
}

@Composable
private fun About(model: Model) {
    val got = load(model) { it.status() }
    SectionTitle("About")
    Fact("App", BuildConfig.VERSION_NAME)
    got.value?.let { Fact("Server", it.version + if (it.demo) ", demo with invented companies" else "") }
    Hint("Tradeloft works things out and shows its reasons. It isn't advice, and it never places an order. The typeface is Anek Latin, under the SIL Open Font License; the icons are Lucide, under the ISC licence.", Modifier.padding(top = 10.dp))
}
