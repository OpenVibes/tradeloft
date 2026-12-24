package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.CoinPrice
import com.openvibes.tradeloft.data.Coins
import com.openvibes.tradeloft.data.Currency
import com.openvibes.tradeloft.data.Holding
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.Trade
import com.openvibes.tradeloft.logic.Own
import com.openvibes.tradeloft.logic.Times
import kotlinx.coroutines.delay
import kotlinx.serialization.json.put
import java.io.IOException
import java.time.LocalDate

/** Finds a coin; the largest ones are there before anything is typed. */
@Composable
fun CoinPicker(model: Model, close: () -> Unit, onPick: (Instrument) -> Unit) {
    var text by rememberSaveable { mutableStateOf("") }
    var found by remember { mutableStateOf<Coins?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(text) {
        if (text.isNotBlank()) delay(250)
        try {
            found = model.api.coins(text.trim())
            error = null
        } catch (e: IOException) {
            if (!model.ended(e)) error = e.message
        }
    }
    Sheet("Which coin?", close) {
        Field(text, { text = it }, "Name or symbol", hint = "Bitcoin")
        Column(Modifier.heightIn(min = 460.dp)) { // Tall from the start: the sheet doesn't grow when the list arrives.
            found?.coins.orEmpty().forEach { x ->
                OpenRow(x.name, x.symbol, { close(); onPick(x) })
                Line()
            }
            when {
                error != null -> Hint(error.orEmpty())
                found == null -> Hint("Looking…")
                found?.coins?.isEmpty() == true -> Hint("No coin found by that name.")
            }
        }
    }
}

/** The currencies one can pay with; until the list is here, the one that is chosen. */
@Composable
private fun currencies(model: Model, now: String): List<Pair<String, String>> {
    val got = load(model, "currencies") { it.coins("").currencies }
    return (got.value ?: listOf(Currency(now))).map { it.code to listOf(it.code, it.name).filter(String::isNotBlank).joinToString(", ") }
}

private val amounts = mapOf("have" to "How much %s you have", "buy" to "How much %s you got", "sell" to "How much %s you sold")
private val sums = mapOf("have" to "Paid for all of it", "buy" to "Paid in all", "sell" to "Got in all")

/** Writes down a coin: how much of it, the whole sum, and the currency of that sum. [has] is what is owned of it now. */
@Composable
fun CoinSheet(model: Model, x: Instrument, has: Holding?, start: String, close: () -> Unit) {
    val store = model.app.store
    var kind by rememberSaveable { mutableStateOf(start) }
    var quantity by rememberSaveable { mutableStateOf("") }
    var total by rememberSaveable { mutableStateOf("") }
    var currency by rememberSaveable { mutableStateOf(has?.paid?.lastOrNull()?.currency ?: store.coinCurrency) }
    var note by rememberSaveable { mutableStateOf("") }
    var on by rememberSaveable { mutableStateOf(LocalDate.now().toString()) }
    var price by remember { mutableStateOf<CoinPrice?>(null) }
    val choices = currencies(model, currency)
    LaunchedEffect(currency) {
        price = null
        price = try {
            model.api.coinPrice(x.id, currency)
        } catch (e: IOException) {
            model.ended(e)
            null
        }
    }
    val q = typed(quantity)
    val t = typed(total)
    Sheet(x.name.ifBlank { x.symbol }, close) {
        Segmented(kinds, kind, { kind = it }, Modifier.fillMaxWidth())
        Field(quantity, { quantity = it }, amounts.getValue(kind).format(x.symbol), hint = "0.00", keyboard = KeyboardType.Decimal)
        Pair {
            Field(total, { total = it }, sums.getValue(kind), Modifier.weight(1f), keyboard = KeyboardType.Decimal)
            Choice("In which currency", choices, currency, { currency = it }, Modifier.weight(1f))
        }
        val sum = Own.coinSum(kind, x.symbol, q, t, currency, price?.here, has?.quantity, has?.paid.orEmpty())
        if (sum.isNotBlank()) Hint(sum)
        if (kind != "have") DayField("On", Times.date(on), { on = it.toString() })
        Field(note, { note = it }, "A note, if you like")
        Submit(model, "Write it down", "Written down", (q ?: 0.0) > 0 && (t ?: 0.0) > 0, close) { api ->
            api.coin(x.id, kind.takeIf { it != "have" }, q ?: 0.0, t ?: 0.0, currency, on, note.trim())
            store.coinCurrency = currency
        }
    }
}

@Composable
internal fun FixCoin(model: Model, t: Trade, leave: () -> Unit, close: () -> Unit) {
    var quantity by rememberSaveable(t.n) { mutableStateOf(plain(t.quantity)) }
    var total by rememberSaveable(t.n) { mutableStateOf(plain(t.total)) }
    var currency by rememberSaveable(t.n) { mutableStateOf(t.currency) }
    var note by rememberSaveable(t.n) { mutableStateOf(t.note) }
    var on by rememberSaveable(t.n) { mutableStateOf(t.date.orEmpty()) }
    val choices = currencies(model, currency)
    val q = typed(quantity)
    val s = typed(total)
    Sheet("Correct a trade in ${t.symbol}", close) {
        Field(quantity, { quantity = it }, "How much ${t.symbol}", keyboard = KeyboardType.Decimal)
        Pair {
            Field(total, { total = it }, if (t.side == "sell") "Got in all" else "Paid in all", Modifier.weight(1f), keyboard = KeyboardType.Decimal)
            Choice("In which currency", choices, currency, { currency = it }, Modifier.weight(1f))
        }
        DayField("On", Times.date(on), { on = it.toString() })
        Field(note, { note = it }, "Note")
        Submit(model, "Save", "Corrected", (q ?: 0.0) > 0 && (s ?: 0.0) > 0, close) { api ->
            api.editTrade(t.n) {
                put("quantity", q)
                put("total", s)
                put("currency", currency)
                put("note", note.trim())
                if (on.isNotBlank() && on != t.date) put("date", on)
            }
        }
        Btn("Remove this trade", {
            leave()
            model.actWithUndo("Trade removed") { it.dropTrade(t.n) }
        }, Modifier.fillMaxWidth(), Look.Danger)
    }
}
