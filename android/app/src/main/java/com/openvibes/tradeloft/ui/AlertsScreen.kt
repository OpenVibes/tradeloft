package com.openvibes.tradeloft.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Alert
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.realMinus

@Composable
fun AlertsScreen(model: Model) {
    var quiet by rememberSaveable { mutableStateOf(false) }
    val alerts = load(model, quiet, on = setOf("alert", "read")) { it.alerts(quiet = quiet) }
    Column {
        Header("Alerts", model::back) {
            IconBtn(Icons.Eye, "What you watch for", { model.open(Place.Watches) })
        }
        Pull(alerts) {
            ScrollPage {
                CopyLine(alerts, "From")
                Waiting(alerts)
                val shown = alerts.value ?: return@ScrollPage
                if (shown.unread > 0) {
                    Btn("Mark all read", {
                        model.app.notifier.clearAlerts()
                        model.act { it.readAlerts(null); model.refreshUnread() }
                    }, Modifier.padding(bottom = 6.dp), icon = Icons.Check)
                }
                if (shown.alerts.isEmpty()) Empty("No alerts yet", "A trend that turns or a price that is reached shows here.") { Btn("What you watch for", { model.open(Place.Watches) }) }
                shown.alerts.forEach { AlertRow(model, it) }
                TextLink(if (quiet) "Hide what only waits for the daily note" else "Show what only waits for the daily note", { quiet = !quiet }, Modifier.padding(top = 10.dp))
            }
        }
    }
}

@Composable
private fun AlertRow(model: Model, a: Alert) {
    val browse = rememberBrowser(model)
    Row(
        Modifier.fillMaxWidth().clickable {
            if (!a.read) model.readAlert(a.n)
            if (Links.isWeb(a.link)) browse(a.link.orEmpty()) else Links.place(a).takeIf { it != "alerts" }?.let { openPlace(model, it) }
        }.semantics(mergeDescendants = true) { stateDescription = if (a.read) "Read" else "Unread" }.padding(vertical = 11.dp),
    ) {
        if (!a.read) {
            Dot(Loft.look, Modifier.padding(top = 7.dp))
            Spacer(Modifier.width(10.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(realMinus(a.title), style = if (a.read) Type.body else Type.strong)
            if (a.body.isNotBlank()) Text(realMinus(a.body), style = Type.small, color = Loft.quiet, modifier = Modifier.padding(top = 2.dp))
            Hint(Times.ago(a.at), Modifier.padding(top = 2.dp))
        }
    }
    Line()
}
