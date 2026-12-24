package com.openvibes.tradeloft.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Plan
import com.openvibes.tradeloft.data.PlanOdds
import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import kotlin.math.roundToInt

/** Entry, stop, target, size and odds, with levels a person can change. Indian stocks only. */
@Composable
fun PlanScreen(model: Model, id: String) {
    var capital by rememberSaveable { mutableStateOf("${model.app.store.capital}") }
    var risk by rememberSaveable { mutableStateOf("1") }
    var entry by rememberSaveable { mutableStateOf("") }
    var stop by rememberSaveable { mutableStateOf("") }
    var target by rememberSaveable { mutableStateOf("") }
    var asked by rememberSaveable { mutableStateOf(listOf(capital, risk, "", "", "")) }
    val focus = LocalFocusManager.current
    val plan = load(model, id, asked) { api ->
        val levels = listOf("entry", "stop", "target").zip(asked.drop(2)).mapNotNull { (k, v) -> typed(v)?.let { k to it } }.toMap()
        api.plan(id, typed(asked[0]) ?: 100_000.0, typed(asked[1]) ?: 1.0, levels)
    }
    fun work() {
        focus.clearFocus()
        typed(capital)?.let { model.app.store.capital = it.roundToInt() }
        asked = listOf(capital, risk, entry, stop, target)
    }
    Column {
        Header("Plan for ${id.substringAfter(':')}", model::back)
        ScrollPage {
            Hint("Arithmetic by your own rules, not advice. Tradeloft never places an order.")
            Waiting(plan, Modifier.padding(top = 8.dp))
            plan.value?.let { PlanResult(it) }

            SectionTitle("Your numbers")
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Field(capital, { capital = it }, "Money for it, ₹", Modifier.weight(1f), keyboard = KeyboardType.Decimal)
                    Field(risk, { risk = it }, "Most to lose, %", Modifier.weight(1f), keyboard = KeyboardType.Decimal)
                }
                Field(entry, { entry = it }, "Entry", hint = plan.value?.let { Money.num(it.trigger, 2) }, keyboard = KeyboardType.Decimal)
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Field(stop, { stop = it }, "Stop", Modifier.weight(1f), hint = plan.value?.let { Money.num(it.stop, 2) }, keyboard = KeyboardType.Decimal)
                    Field(target, { target = it }, "Target", Modifier.weight(1f), hint = plan.value?.let { Money.num(it.target, 2) }, keyboard = KeyboardType.Decimal)
                }
                Hint("Leave a level empty to have it worked out.")
                Btn("Work it out", ::work, Modifier.fillMaxWidth(), Look.Main, enabled = typed(capital) != null && typed(risk) != null)
            }
        }
    }
}

@Composable
private fun PlanResult(p: Plan) {
    Text(
        if (p.setupToday) "Today's chart shows a ${p.label}." else "No setup on today's chart, so these are plain levels: ${p.stopRule}.",
        style = Type.body, modifier = Modifier.padding(top = 10.dp, bottom = 10.dp),
    )
    Panel { PlanLevels(p) }
    PlanSize(p, Modifier.padding(top = 12.dp))
    p.odds?.let { PlanOddsView(it, Modifier.padding(top = 16.dp)) }
}

@Composable
fun PlanLevels(p: Plan) {
    fun away(level: Double) = if (p.trigger > 0) Money.pct((level / p.trigger - 1) * 100) else ""
    Fact("Target", "${Money.money(p.target, "INR")}  ${away(p.target)}")
    Line()
    Fact(if (p.setupToday) "Buy above" else "Entry", Money.money(p.trigger, "INR"))
    Line()
    Fact("Stop", "${Money.money(p.stop, "INR")}  ${away(p.stop)}")
}

@Composable
fun PlanSize(p: Plan, modifier: Modifier = Modifier) {
    Column(modifier) {
        Text(
            if (p.quantity > 0) {
                "With ${Money.money(p.capital, "INR", 0)}: ${Words.plural(p.quantity, "share")} for ${Money.money(p.putsIn, "INR", 0)}. " +
                    "At the stop you lose ${Money.money(p.losesAtStop, "INR", 0)}, at the target you make ${Money.money(p.makesAtTarget, "INR", 0)}" +
                    (p.chargesPct?.let { ", less ${Money.num(it, 2)}% in charges." } ?: ".")
            } else {
                "With ${Money.money(p.capital, "INR", 0)} and this stop, your limit on losses leaves no room for a single share."
            },
            style = Type.body,
        )
        val time = listOfNotNull(p.validUntil?.let { "The entry counts until ${Times.day(it)}." }, p.holdingDays?.let { "Out after $it trading days if neither level is reached." })
        if (time.isNotEmpty()) Hint(time.joinToString(" "), Modifier.padding(top = 4.dp))
    }
}

/** What came first in replays of the stock's own last year, out of 100. */
@Composable
fun PlanOddsView(o: PlanOdds, modifier: Modifier = Modifier) {
    val target = o.targetFirst ?: return Hint(o.note, modifier)
    val stop = o.stopFirst ?: 0.0
    val neither = o.neither ?: (100 - target - stop)
    val parts = listOf(Triple("Target first", target, Loft.up), Triple("Neither", neither, Loft.edge), Triple("Stop first", stop, Loft.down))
    Column(modifier) {
        Text("Out of 100 replays", style = Type.label)
        Row(
            Modifier.fillMaxWidth().padding(vertical = 8.dp).clip(Rounded).semantics { contentDescription = parts.joinToString(", ") { "${it.first} ${it.second.roundToInt()}" } },
            horizontalArrangement = Arrangement.spacedBy(2.dp),
        ) { parts.filter { it.second >= 0.5 }.forEach { Box(Modifier.weight(it.second.toFloat()).height(12.dp).background(it.third)) } }
        parts.forEach { (name, n, color) -> KeyItem("$name ${n.roundToInt()}") { drawRect(color) } }
        o.withTrend?.let { t ->
            if (t.targetFirst != null && t.stopFirst != null) Hint("If it keeps moving the way it did last year: target first ${t.targetFirst.roundToInt()}, stop first ${t.stopFirst.roundToInt()}.", Modifier.padding(top = 6.dp))
        }
        Hint("Replayed from its own last year, with that year's rise or fall taken out.", Modifier.padding(top = 4.dp))
    }
}
