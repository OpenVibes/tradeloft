package com.openvibes.tradeloft.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.Pick
import com.openvibes.tradeloft.data.Picks
import com.openvibes.tradeloft.data.StockRef
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus
import kotlin.math.roundToInt
import kotlin.math.sqrt

@Composable
fun PicksScreen(model: Model) {
    var capital by remember { mutableIntStateOf(model.app.store.capital) }
    val lens = model.lens
    val got = load(model, lens, capital, on = setOf("picks")) { it.picks(lens, capital) }
    var amount by remember { mutableStateOf(false) }
    Column {
        Header("Picks") { IconBtn(Icons.Sliders, "Your own rules", { model.open(Place.Screener) }) }
        Pull(got) {
            ScrollPage {
                Segmented(listOf("swing" to "Days to weeks", "year" to "About a year"), lens, { model.lens = it }, Modifier.fillMaxWidth())
                CopyLine(got)
                Waiting(got)
                got.value?.let { p -> PicksBody(model, p, capital) { amount = true } }
            }
        }
    }
    if (amount) {
        var text by remember { mutableStateOf("$capital") }
        val n = typed(text)
        Sheet("Money for one pick", { amount = false }) {
            Field(text, { text = it }, "Amount, ₹", keyboard = KeyboardType.Decimal)
            Hint("Only used to work out how many shares fit your limits. Tradeloft never places an order.")
            Btn("Use this amount", {
                amount = false
                capital = (n ?: 0.0).roundToInt()
                model.app.store.capital = capital
            }, Modifier.fillMaxWidth(), Look.Main, enabled = n != null && n >= 1000)
        }
    }
}

@Composable
private fun PicksBody(model: Model, p: Picks, capital: Int, changeAmount: () -> Unit) {
    KeepCurrent(model, remember(p) { p.picks.map { it.id } })
    val n = p.picks.size
    Text(
        Words.standing(n, p.picks.count { it.now?.state == "off" }),
        style = Type.heading, modifier = Modifier.padding(top = 18.dp, bottom = 4.dp),
    )
    if (n == 0) {
        Text(realMinus(p.whyNone.ifBlank { "None of ${Words.plural(p.looked, "stock")} passed every gate." }), style = Type.body)
        Hint("Waiting is a position too. The gates are the same every day.", Modifier.padding(top = 4.dp))
    } else {
        val from = Times.date(p.d)?.let { " Chosen from the closing prices of ${Times.day(it)}." }.orEmpty()
        Hint("They passed the same gates every stock faces. That isn't a promise, and the case against is on each card.$from")
    }
    p.regime?.text?.takeIf { it.isNotBlank() }?.let { Hint(realMinus(it), Modifier.padding(top = 4.dp)) }
    p.picks.forEach { PickCard(model, it, capital, changeAmount) }

    if (p.gates.isNotEmpty()) {
        SectionTitle("From ${Words.plural(p.looked, "stock")} to ${if (n == 0) "none" else "$n"}")
        Funnel(p.gates)
    }
    if (p.near.isNotEmpty()) {
        SectionTitle("Just missed")
        p.near.forEach { x ->
            OpenRow(x.name.ifBlank { x.symbol }, realMinus(x.missing), { model.open(Place.Stock(x.id)) })
            Line()
        }
    }
    p.record?.let {
        SectionTitle("How good have these been?")
        Text(Words.record(it), style = Type.body)
        TextLink("Every pick and how it ended", { model.open(Place.Record) })
    }
}

/** How many were left after each gate. The bar goes by the root, so the last few can still be seen. */
@Composable
private fun Funnel(gates: List<Pair<String, Int>>) {
    val most = gates.maxOf { it.second }.coerceAtLeast(1)
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        gates.forEach { (words, left) ->
            Column(Modifier.fillMaxWidth().semantics(mergeDescendants = true) {}) {
                Row {
                    Text("$left", style = Type.strong, modifier = Modifier.width(48.dp))
                    Text(realMinus(words), style = Type.small, modifier = Modifier.weight(1f))
                }
                Box(Modifier.padding(top = 3.dp).fillMaxWidth().height(5.dp)) {
                    Box(Modifier.fillMaxWidth(sqrt(left / most.toFloat()).coerceIn(0.01f, 1f)).height(5.dp).clip(Rounded).background(Loft.edge))
                }
            }
        }
    }
}

@Composable
private fun PickCard(model: Model, p: Pick, capital: Int, changeAmount: () -> Unit) {
    val x = Instrument(p.id, p.symbol, p.name, currency = "INR", sector = p.sector)
    Panel(Modifier.padding(top = 14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(p.symbol, style = Type.heading)
                Hint(listOf(p.name, p.sector).filter { it.isNotBlank() }.joinToString(", "))
            }
            Column(horizontalAlignment = Alignment.End, modifier = Modifier.padding(start = 10.dp)) {
                PriceText(model, x, p.quote)
                ChangeText(model, p.id, p.quote)
            }
        }
        p.now?.let { Banner("${it.text}.", if (it.state == "off") Loft.down else Loft.duck) }
        Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            TrendWord(p.trend, modifier = Modifier.weight(1f))
            Spark(p.spark, Modifier.width(110.dp).height(34.dp))
        }
        Case("Why", p.why, "up")
        Case("The case against", p.against, "down")
        Case("What proves it wrong", p.wrongIf, "")
        val plan = p.plan
        if (plan != null) {
            Text("Plan and size", style = Type.name, modifier = Modifier.padding(top = 16.dp, bottom = 2.dp))
            PlanLevels(plan)
            PlanSize(plan, Modifier.padding(top = 6.dp))
            TextLink("Change the amount, ${Money.money(capital.toDouble(), "INR", 0)}", changeAmount)
            plan.odds?.let { PlanOddsView(it, Modifier.padding(top = 4.dp)) }
        } else if (p.chance != null) {
            Hint("${p.chance.roundToInt()} in 100 to beat a typical stock over a year.", Modifier.padding(top = 12.dp))
        }
        Btn("Open ${p.symbol}", { model.open(Place.Stock(p.id)) }, Modifier.fillMaxWidth().padding(top = 12.dp))
        Btn("Have an agent argue against it", {
            model.open(
                Place.Ask(
                    listOf(StockRef(p.id, p.symbol, p.name)),
                    "Tradeloft's rules picked ${p.symbol}. Argue against it: what is wrong with this pick, what do the rules not see, and what would you need to know before anyone relies on it?",
                ),
            )
        }, Modifier.fillMaxWidth().padding(top = 8.dp))
    }
}

/** For, against and wrong-if all get the same size. */
@Composable
private fun Case(title: String, lines: List<String>, way: String) {
    if (lines.isEmpty()) return
    Text(title, style = Type.name, modifier = Modifier.padding(top = 14.dp))
    lines.forEach { Reason(realMinus(it), way, Modifier.padding(top = 5.dp)) }
}

@Composable
fun RecordScreen(model: Model) {
    var lens by remember { mutableStateOf(model.lens) }
    val got = load(model, lens, on = setOf("picks")) { it.record(lens) }
    Column {
        Header("The record", model::back)
        Pull(got) {
            ScrollPage {
                Segmented(listOf("swing" to "Days to weeks", "year" to "About a year"), lens, { lens = it }, Modifier.fillMaxWidth())
                CopyLine(got)
                Waiting(got)
                got.value?.let { r ->
                    Text(Words.record(r), style = Type.body, modifier = Modifier.padding(top = 14.dp))
                    Hint("${Words.plural(r.made, "pick")}, written down on the day with the price and never edited.", Modifier.padding(top = 6.dp, bottom = 8.dp))
                    if (r.items.isEmpty()) Empty("No picks yet", "The first one shows here the day something passes every gate.")
                    r.items.forEach { p ->
                        val end = p.result ?: p.nowPct
                        val nifty = p.benchResult?.let { ", NIFTY ${Money.pct(it)}" }.orEmpty()
                        val closed = p.closedOn?.let { " on ${Times.day(it)}" }.orEmpty()
                        OpenRow(
                            p.name.ifBlank { p.symbol }, "Picked ${Times.day(p.d)} at ${Money.money(p.price, "INR")}\n${Words.pickStatus(p.status)}$closed$nifty",
                            { model.open(Place.Stock(p.id)) },
                        ) { if (end != null) Change(end, Type.strong) }
                        Line()
                    }
                }
            }
        }
    }
}
