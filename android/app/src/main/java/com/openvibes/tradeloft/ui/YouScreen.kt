package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

@Composable
fun YouScreen(model: Model) {
    val got = load(model, on = setOf("task")) { it.tasks() }
    Column {
        Header("You")
        Pull(got) {
            ScrollPage {
                Btn("Ask an agent", { model.open(Place.Ask()) }, Modifier.fillMaxWidth(), Look.Main)
                CopyLine(got)
                Waiting(got)
                val open = got.value?.tasks.orEmpty().filter { it.isOpen }
                if (open.isNotEmpty()) {
                    SectionTitle("Being worked on")
                    open.forEach { TaskRow(model, it) }
                }
                Column(Modifier.padding(top = 18.dp)) {
                    OpenRow("Research", "Pages, comparisons, collections and decisions", { model.open(Place.Research) }, Icons.Page)
                    Line()
                    OpenRow("Questions you asked", "And what the agents found", { model.open(Place.Tasks) }, Icons.List)
                    Line()
                    OpenRow("Watches", "What Tradeloft keeps an eye on for you", { model.open(Place.Watches) }, Icons.Eye)
                    Line()
                    OpenRow("The market", "Breadth, sectors, and what moves it from abroad", { model.open(Place.Market) }, Icons.Globe)
                    Line()
                    OpenRow("Settings", "Colours, notifications, data sources, account", { model.open(Place.Settings) }, Icons.Sliders)
                }
            }
        }
    }
}
