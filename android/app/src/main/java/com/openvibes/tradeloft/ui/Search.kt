package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Found
import com.openvibes.tradeloft.data.Instrument
import kotlinx.coroutines.delay
import java.io.IOException

private class Search(val found: Found?, val error: String?, val busy: Boolean)

/** Asks the server once the typing pauses. A name nobody stored yet is looked up on the web, which takes a moment. */
@Composable
private fun search(model: Model, text: String): Search {
    var state by remember { mutableStateOf(Search(null, null, false)) }
    LaunchedEffect(text) {
        val q = text.trim()
        if (q.length < 2) {
            state = Search(null, null, false)
            return@LaunchedEffect
        }
        state = Search(state.found, null, true)
        delay(300)
        state = try {
            Search(model.api.search(q), null, false)
        } catch (e: IOException) {
            if (model.ended(e)) Search(null, null, false) else Search(null, e.message, false)
        }
    }
    return state
}

@Composable
private fun StockRows(stocks: List<Instrument>, onPick: (Instrument) -> Unit) {
    stocks.take(20).forEach { x ->
        OpenRow(x.name.ifBlank { x.symbol }, listOf(x.id.replace(":", " "), x.sector).filter { it.isNotBlank() }.joinToString(", "), { onPick(x) })
        Line()
    }
}

/** Finds one stock and hands it over. */
@Composable
fun StockPicker(model: Model, title: String, close: () -> Unit, onPick: (Instrument) -> Unit) {
    var text by rememberSaveable { mutableStateOf("") }
    val result = search(model, text)
    Sheet(title, close) {
        Field(text, { text = it }, "Name or symbol", hint = "HAL")
        val stocks = result.found?.stocks.orEmpty()
        Column {
            StockRows(stocks) {
                close()
                onPick(it)
            }
        }
        when {
            result.error != null -> Hint(result.error)
            result.busy -> Hint("Looking…")
            result.found != null && stocks.isEmpty() -> Hint("No stock found by that name.")
        }
    }
}

@Composable
fun SearchScreen(model: Model) {
    var text by rememberSaveable { mutableStateOf("") }
    val result = search(model, text)
    Column {
        Header("Search", model::back)
        ScrollPage {
            Field(text, { text = it }, "Stock, page or collection", Modifier.padding(bottom = 12.dp), hint = "HAL")
            result.error?.let { Trouble(it, null) }
            val found = result.found
            if (found != null) {
                StockRows(found.stocks) { model.open(Place.Stock(it.id)) }
                if (found.pages.isNotEmpty()) SectionTitle("Pages")
                found.pages.forEach { PageRow(model, it) }
                if (found.comparisons.isNotEmpty()) SectionTitle("Comparisons")
                found.comparisons.forEach { ComparisonRow(model, it) }
                if (found.collections.isNotEmpty()) SectionTitle("Collections")
                found.collections.forEach { CollectionRow(model, it) }
                if (!result.busy && found.stocks.isEmpty() && found.pages.isEmpty() && found.comparisons.isEmpty() && found.collections.isEmpty()) {
                    Empty("Nothing found", "Try the company's name, or its exchange symbol.")
                }
            }
            if (result.busy) Hint("Looking…", Modifier.padding(vertical = 12.dp))
            else if (found == null && result.error == null) Hint("Type at least two letters.")
        }
    }
}
