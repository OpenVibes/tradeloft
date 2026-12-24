@file:OptIn(ExperimentalMaterial3Api::class)

package com.openvibes.tradeloft.ui

import android.content.Context
import android.net.Uri
import android.util.Base64
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.Text
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Holding
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.Paid
import com.openvibes.tradeloft.data.ReadIn
import com.openvibes.tradeloft.data.ReadLine
import com.openvibes.tradeloft.data.Trade
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Own
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.put
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

private const val DAY = 86_400_000L

/** A day up to today, chosen from a calendar. Null is a day nobody remembers. */
@Composable
internal fun DayField(label: String, day: LocalDate?, onChange: (LocalDate) -> Unit, modifier: Modifier = Modifier) {
    var open by remember { mutableStateOf(false) }
    val shown = day?.let { Times.dayWithYear(it.toString()) } ?: "Not known"
    Column(modifier.fillMaxWidth()) {
        Text(label, style = Type.label, modifier = Modifier.padding(bottom = 6.dp))
        Row(
            Modifier.fillMaxWidth().clip(Rounded).background(Loft.deep).border(1.dp, Loft.edge, Rounded)
                .clickable(onClickLabel = "Change", role = Role.Button) { open = true }.semantics { contentDescription = "$label: $shown" }
                .defaultMinSize(minHeight = 56.dp).padding(horizontal = 14.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(shown, style = Type.body, modifier = Modifier.weight(1f))
            Icon(Icons.Down, null, tint = Loft.quiet)
        }
    }
    if (open) {
        val today = LocalDate.now()
        val state = rememberDatePickerState(
            initialSelectedDateMillis = (day ?: today).toEpochDay() * DAY,
            yearRange = 1990..today.year,
            selectableDates = object : SelectableDates {
                override fun isSelectableDate(utcTimeMillis: Long) = utcTimeMillis / DAY <= today.toEpochDay()
                override fun isSelectableYear(year: Int) = year <= today.year
            },
        )
        DatePickerDialog(
            onDismissRequest = { open = false },
            confirmButton = {
                Btn("Choose", {
                    state.selectedDateMillis?.let { onChange(Instant.ofEpochMilli(it).atZone(ZoneOffset.UTC).toLocalDate()) }
                    open = false
                }, Modifier.padding(end = 10.dp, bottom = 10.dp), Look.Main)
            },
            dismissButton = { Btn("Cancel", { open = false }, Modifier.padding(bottom = 10.dp)) },
        ) { DatePicker(state, showModeToggle = false) }
    }
}

/** Two short fields side by side, so that the button stays above the keyboard. */
@Composable
internal fun Pair(content: @Composable RowScope.() -> Unit) = Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp), content = content)

internal fun plain(n: Double?): String = n?.toBigDecimal()?.stripTrailingZeros()?.toPlainString().orEmpty()

internal val kinds = listOf("have" to "Own it already", "buy" to "Bought", "sell" to "Sold")

/** Writes down a holding or a trade. [has] is what is owned of it now. */
@Composable
fun OwnSheet(model: Model, x: Instrument, has: Holding?, start: String, close: () -> Unit) {
    if (x.kind == "crypto") return CoinSheet(model, x, has, start, close)
    var kind by rememberSaveable { mutableStateOf(start) }
    var quantity by rememberSaveable { mutableStateOf("") }
    var price by rememberSaveable { mutableStateOf("") }
    var charges by rememberSaveable { mutableStateOf("") }
    var note by rememberSaveable { mutableStateOf("") }
    var on by rememberSaveable { mutableStateOf(LocalDate.now().toString()) }
    val q = typed(quantity)
    val p = typed(price)
    val c = typed(charges)
    Sheet(Words.label(x), close) {
        Segmented(kinds, kind, { kind = it }, Modifier.fillMaxWidth())
        Pair {
            Field(quantity, { quantity = it }, when (kind) { "have" -> "Shares you own"; "buy" -> "Shares bought"; else -> "Shares sold" }, Modifier.weight(1f), keyboard = KeyboardType.Decimal)
            Field(price, { price = it }, if (kind == "have") "Average price" else "Price per share", Modifier.weight(1f), keyboard = KeyboardType.Decimal)
        }
        if (kind != "have") {
            Pair {
                DayField("On", Times.date(on), { on = it.toString() }, Modifier.weight(1f))
                Field(charges, { charges = it }, "All charges", Modifier.weight(1f), hint = "0", keyboard = KeyboardType.Decimal)
            }
        }
        Field(note, { note = it }, "A note, if you like")
        val sum = Own.sum(kind, q, p, c, x.currency.ifBlank { "INR" }, has?.quantity, has?.average)
        if (sum.isNotBlank()) Hint(sum)
        val fine = (q ?: 0.0) > 0 && (p ?: 0.0) > 0 && (charges.isBlank() || (c ?: -1.0) >= 0)
        Submit(model, "Write it down", "Written down", fine, close) { api ->
            if (kind == "have") api.own(x.id, q ?: 0.0, p ?: 0.0, note.trim()) else api.traded(x.id, kind, q ?: 0.0, p ?: 0.0, on, c ?: 0.0, note.trim())
        }
    }
}

/** Every trade of one stock, or of all when [x] is null. A tap corrects one. */
@Composable
fun TradesSheet(model: Model, x: Instrument?, close: () -> Unit) {
    val got = load(model, x?.id ?: "all", on = setOf("portfolio")) { it.trades(x?.id.orEmpty()) }
    var fixing by remember { mutableStateOf<Trade?>(null) }
    val now = fixing
    if (now != null) return FixTrade(model, now, close) { fixing = null }
    Sheet(if (x == null) "All trades" else "Trades in ${Words.label(x)}", close) {
        Waiting(got)
        val all = got.value
        if (all?.isEmpty() == true) Hint("None written down.")
        Column(Modifier.heightIn(min = 260.dp)) { // The sheet doesn't grow when the list arrives.
            all.orEmpty().forEach { t ->
                val what = if (t.side == "sell") "Sold" else if (t.date != null) "Bought" else "Owned"
                OpenRow(
                    "${if (x == null) "${t.symbol}: " else ""}$what " + if (t.kind == "crypto") "${Own.coins(t.quantity)} for ${Own.given(listOf(Paid(t.currency, t.total)))}" else "${Own.count(t.quantity)} at ${Money.price(t.price, t.currency)}",
                    listOfNotNull(
                        t.date?.let { Times.dayWithYear(it) } ?: "date not known",
                        if (t.split != 1.0) "now ${Own.count(t.quantity * t.split)} shares" else null,
                        if (t.charges > 0) "charges ${Money.money(t.charges, t.currency)}" else null,
                        "by ${t.by}",
                    ).joinToString(", ") + if (t.note.isBlank()) "" else "\n${t.note}",
                    { fixing = t },
                ) { Icon(Icons.Edit, "Correct", Modifier.padding(start = 10.dp), tint = Loft.quiet) }
                Line()
            }
        }
    }
}

@Composable
private fun FixTrade(model: Model, t: Trade, leave: () -> Unit, close: () -> Unit) {
    if (t.kind == "crypto") return FixCoin(model, t, leave, close)
    var quantity by rememberSaveable(t.n) { mutableStateOf(plain(t.quantity)) }
    var price by rememberSaveable(t.n) { mutableStateOf(plain(t.price)) }
    var charges by rememberSaveable(t.n) { mutableStateOf(if (t.charges > 0) plain(t.charges) else "") }
    var note by rememberSaveable(t.n) { mutableStateOf(t.note) }
    var on by rememberSaveable(t.n) { mutableStateOf(t.date.orEmpty()) }
    val q = typed(quantity)
    val p = typed(price)
    val c = typed(charges)
    Sheet("Correct a trade in ${t.symbol}", close) {
        Pair {
            Field(quantity, { quantity = it }, "Shares", Modifier.weight(1f), keyboard = KeyboardType.Decimal)
            Field(price, { price = it }, "Price per share", Modifier.weight(1f), keyboard = KeyboardType.Decimal)
        }
        Pair {
            DayField("On", Times.date(on), { on = it.toString() }, Modifier.weight(1f))
            Field(charges, { charges = it }, "All charges", Modifier.weight(1f), hint = "0", keyboard = KeyboardType.Decimal)
        }
        Field(note, { note = it }, "Note")
        val fine = (q ?: 0.0) > 0 && (p ?: 0.0) > 0 && (charges.isBlank() || (c ?: -1.0) >= 0)
        Submit(model, "Save", "Corrected", fine, close) { api ->
            api.editTrade(t.n) {
                put("quantity", q)
                put("price", p)
                put("charges", c ?: 0.0)
                put("note", note.trim())
                if (on.isNotBlank() && on != t.date) put("date", on)
            }
        }
        Btn("Remove this trade", {
            leave() // The way back stands at the bottom of the page, which a sheet would hide.
            model.actWithUndo("Trade removed") { it.dropTrade(t.n) }
        }, Modifier.fillMaxWidth(), Look.Danger)
    }
}

private const val MOST = 6_000_000

/** The file as base64, or a sentence that says why not. */
private suspend fun read(context: Context, uri: Uri): String = withContext(Dispatchers.IO) {
    val all = ByteArrayOutputStream()
    val part = ByteArray(64 * 1024)
    (context.contentResolver.openInputStream(uri) ?: throw IOException("I can't open that file.")).use { from ->
        while (true) {
            val n = from.read(part)
            if (n < 0) break
            all.write(part, 0, n)
            if (all.size() > MOST) throw IOException("That file is too big for a list of holdings.")
        }
    }
    Base64.encodeToString(all.toByteArray(), Base64.NO_WRAP)
}

/** A broker's file or pasted lines: read first, shown as it was understood, written down only after a yes. */
@Composable
fun BringSheet(model: Model, close: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var text by rememberSaveable { mutableStateOf("") }
    var file by remember { mutableStateOf("") }
    var got by remember { mutableStateOf<ReadIn?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var replace by remember { mutableStateOf(false) }

    fun look(uri: Uri?) {
        busy = true
        error = null
        scope.launch {
            try {
                file = if (uri == null) "" else read(context, uri)
                got = model.api.bringIn(if (uri == null) text else "", file)
                replace = false
            } catch (e: IOException) {
                if (!model.ended(e)) error = e.message ?: "I can't read that file."
            } catch (_: SecurityException) {
                error = "I'm not allowed to open that file."
            }
            busy = false
        }
    }
    val choose = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { if (it != null) look(it) }
    Sheet("Bring in your holdings", close) {
        val r = got
        if (r == null) {
            Hint("The holdings or trade book your broker gives you, as CSV or Excel. Nothing is saved before you have seen how it was read.")
            Btn("Choose a file", { choose.launch("*/*") }, Modifier.fillMaxWidth(), Look.Main, enabled = !busy)
            Field(text, { text = it }, "Or lines: name, shares, average price", hint = "HAL 25 4200\nInfosys 40 1512.50", lines = 4)
            Hint("A date at the end makes it a purchase on that day.")
            error?.let { Text(it, style = Type.body, color = Loft.down) }
            Btn(if (busy) "One moment…" else "Read the lines", { look(null) }, Modifier.fillMaxWidth(), enabled = !busy && text.isNotBlank())
        } else {
            Text(Own.readAs(r.kind, r.new, r.same, r.differs, r.problems), style = Type.body)
            Column { r.rows.take(200).forEach { ReadRow(it) } }
            if (r.differs > 0) Tick(replace, "Also change the ${r.differs} that ${if (r.differs == 1) "differs" else "differ"} to what is in here") { replace = it }
            val n = r.new + if (replace) r.differs else 0
            Submit(model, if (n == 0) "Nothing to add" else "Add $n", "${Words.plural(n, if (r.kind == "trades") "trade" else "holding")} written down", n > 0, close) {
                it.bringIn(if (file.isEmpty()) text else "", file, save = true, replace = replace)
            }
            Btn("Back", { got = null }, Modifier.fillMaxWidth())
        }
    }
}

@Composable
private fun ReadRow(x: ReadLine) {
    val (word, color) = when (x.state) {
        "new" -> "New" to Loft.up
        "same" -> "Already here" to Loft.quiet
        "differs" -> "Differs" to Loft.look
        else -> "Not read" to Loft.down
    }
    Row(Modifier.fillMaxWidth().semantics(mergeDescendants = true) {}.padding(vertical = 8.dp)) {
        Column(Modifier.weight(1f).padding(end = 10.dp)) {
            Text(if (x.id == null) x.text else x.symbol.ifBlank { x.name }, style = Type.strong, color = if (x.id == null) Loft.quiet else Loft.chalk)
            if (x.id != null) {
                val what = if (x.side == "sell") "Sold" else if (x.date != null) "Bought" else "Owned"
                Hint("$what ${x.quantity?.let(Own::count) ?: "–"} at ${Money.price(x.price, x.currency)}" + (x.date?.let { " on ${Times.dayWithYear(it)}" } ?: ""))
            }
            if (x.note.isNotBlank() && x.state != "same") Hint(x.note)
        }
        Text(word, style = Type.label, color = color)
    }
    Line()
}
