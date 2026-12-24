package com.openvibes.tradeloft.logic

import com.openvibes.tradeloft.data.Duck
import com.openvibes.tradeloft.data.Horizon
import com.openvibes.tradeloft.data.Instrument
import com.openvibes.tradeloft.data.PickRecord
import com.openvibes.tradeloft.data.Quote
import com.openvibes.tradeloft.data.Watch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlin.math.roundToInt

/** The words the screens share. */
object Words {
    fun plural(n: Int, one: String, many: String = "${one}s"): String = "${Money.num(n.toDouble(), 0)} ${if (n == 1) one else many}"

    /** "a, b and c" */
    fun list(items: List<String>): String = when (items.size) {
        0 -> ""
        1 -> items[0]
        else -> items.dropLast(1).joinToString(", ") + " and " + items.last()
    }

    fun lower(text: String): String = if (text.length > 1 && text[0].isUpperCase() && text[1].isLowerCase()) text.replaceFirstChar { it.lowercase() } else text
    fun upper(text: String): String = text.replaceFirstChar { it.uppercase() }

    /** The start of a longer text, cut between words. List marks in it mean nothing on one line. */
    fun short(text: String, most: Int = 150): String {
        val line = text.replace(Regex("\\s-(?=\\s|$)"), "").trim()
        return if (line.length <= most) line else line.take(most).substringBeforeLast(' ').trimEnd(',', '.', ':', ';') + "…"
    }

    /** The headline over the picks. [off] of the [n] have already fallen through their stop today. */
    fun standing(n: Int, off: Int): String {
        val left = n - off
        val still = if (off > 0) "still " else ""
        return when {
            n == 0 -> "Nothing qualifies right now"
            left <= 0 -> "None of the last plans still holds"
            left == 1 -> "One stock ${still}stands out"
            else -> "${when (left) { 2 -> "Two"; 3 -> "Three"; else -> "$left" }} stocks ${still}stand out"
        }
    }

    /** The last line of Today: how many of the [following] stocks had nothing to say. */
    fun quiet(following: Int, quiet: Int): String = when {
        following == 0 -> "You don't follow any stock yet. Follow some and their news shows up here."
        quiet == 0 -> "That's everything you follow."
        quiet == 1 -> "Nothing changed in the one other stock you follow."
        else -> "Nothing else changed in the other $quiet you follow."
    }

    // ---- trend

    fun trend(state: String): String = when (state) {
        "up" -> "Uptrend"
        "weakening" -> "Uptrend weakening"
        "down" -> "Downtrend"
        "recovering" -> "Recovering"
        else -> "No call yet"
    }

    /** Where a state belongs when a list is sorted by trend: the best first. */
    fun trendOrder(state: String): Int = listOf("up", "recovering", "weakening", "down").indexOf(state).let { if (it < 0) 4 else it }

    // ---- horizons

    val horizons = listOf("1D", "1W", "1M", "1Y", "5Y", "10Y")

    fun horizon(h: String): String = when (h) {
        "1D" -> "a day"
        "1W" -> "a week"
        "1M" -> "a month"
        "1Y" -> "a year"
        "5Y" -> "5 years"
        "10Y" -> "10 years"
        else -> h
    }

    fun horizonShort(h: String): String = when (h) {
        "1D" -> "Day"
        "1W" -> "Week"
        "1M" -> "Month"
        "1Y" -> "Year"
        "5Y" -> "5 yrs"
        "10Y" -> "10 yrs"
        else -> h
    }

    /** The number under a horizon: odds out of 100, or the middle case's yearly return. */
    fun horizonNumber(h: Horizon): String {
        val chance = h.chance
        val case = h.case
        return when {
            chance != null -> chance.roundToInt().toString()
            case != null -> Money.pct(case.cases.middle.aYear, 0)
            else -> Money.NONE
        }
    }

    fun horizonOdds(h: Horizon): String {
        val chance = h.chance
        val case = h.case
        return when {
            chance != null -> "${chance.roundToInt()} in 100 to beat a typical stock over the ${h.over}."
            case != null -> "The middle case returns ${Money.pct(case.cases.middle.aYear, 0)} a year over the ${h.over}."
            else -> "Not enough reported figures to work this one out."
        }
    }

    fun horizonRange(h: Horizon): String {
        val case = h.case
        val range = h.range
        return when {
            case != null -> "From ${Money.pct(case.cases.bad.aYear, 0)} a year in the weak case to ${Money.pct(case.cases.good.aYear, 0)} in the strong one."
            range?.lowPct != null && range.highPct != null -> "8 in 10 times it ends between ${Money.pct(range.lowPct, 0)} and ${Money.pct(range.highPct, 0)}."
            else -> ""
        }
    }

    // ---- prices

    /** A stock goes by its symbol, everything else by its name. */
    fun label(x: Instrument): String = if (x.kind == "stock" || x.kind == "etf") x.symbol.ifBlank { x.id.substringAfter(':') } else x.name.ifBlank { x.symbol }

    fun source(id: String): String = when (id) {
        "nse" -> "NSE"
        "yahoo" -> "Yahoo"
        "daily" -> "last close"
        "demo" -> "demo prices"
        "upstox" -> "Upstox"
        "kite" -> "Kite"
        "finnhub" -> "Finnhub"
        "tiingo" -> "Tiingo"
        "twelvedata" -> "Twelve Data"
        else -> id
    }

    /** Every price says when and from where. */
    fun priceLine(q: Quote?): String = if (q == null) "No price yet" else listOf(Times.ago(q.at), source(q.source)).filter { it.isNotBlank() }.joinToString(", ").let(::upper)

    // ---- evidence, news, decisions

    fun duckStatus(status: String): String = when (status) {
        "holding" -> "Holding"
        "slipping" -> "Slipping"
        "lifted" -> "No longer true"
        else -> "Not measured"
    }

    fun duckReading(d: Duck): String {
        if (!d.measured) return duckStatus(d.status)
        val unit = if (d.unit.orEmpty().startsWith("%")) "%" else ""
        val need = if (d.op == "<") "less than" else "more than"
        return "${duckStatus(d.status)}: ${lower(d.metricName.orEmpty().ifBlank { d.metric.orEmpty() })} is ${Money.num(d.reading)}$unit, needs $need ${Money.num(d.value)}$unit"
    }

    fun lean(n: Int?): String? = when {
        n == null -> null
        n >= 2 -> "Very good for it"
        n == 1 -> "Good for it"
        n == 0 -> "Neutral"
        n == -1 -> "Bad for it"
        else -> "Very bad for it"
    }

    fun call(call: String): String = when (call) {
        "buy" -> "Buy"
        "wait" -> "Wait"
        "skip" -> "Skip"
        "hold" -> "Hold"
        "sell" -> "Sell"
        else -> upper(call)
    }

    // ---- research and agents

    fun pageKind(kind: String): String = when (kind) {
        "note" -> "Note"
        "thesis" -> "Thesis"
        "report" -> "Report"
        "brief" -> "Daily note"
        else -> upper(kind)
    }

    fun mark(mark: String): String = when (mark) {
        "checked" -> "Checked"
        "cited" -> "Cited"
        "differs" -> "Differs"
        else -> "Unproven"
    }

    fun markMeans(mark: String): String = when (mark) {
        "checked" -> "Matches Tradeloft's own number"
        "cited" -> "Has a link, not checked here"
        "differs" -> "Doesn't match Tradeloft's own number"
        else -> "No source and no number to check"
    }

    fun taskStatus(status: String): String = when (status) {
        "queued" -> "Waiting for a free agent"
        "working" -> "Working"
        "done" -> "Done"
        "failed" -> "Failed"
        "cancelled" -> "Cancelled"
        else -> upper(status)
    }

    fun agent(id: String): String = when (id) {
        "claude" -> "Claude"
        "codex" -> "Codex"
        "local" -> "The local model"
        "" -> "Whoever is free"
        else -> upper(id)
    }

    // ---- picks

    fun pickStatus(status: String): String = when (status) {
        "waiting" -> "Waiting for its price"
        "open" -> "Open"
        "target" -> "Hit its target"
        "stopped" -> "Stopped"
        "time" -> "Time ran out"
        "never" -> "Never triggered"
        else -> upper(status)
    }

    fun record(r: PickRecord): String {
        val nothing = if (r.days > 0) " On ${r.daysWithNothing} of ${plural(r.days, "day")} nothing qualified." else ""
        if (!r.enough) return r.note.ifBlank { "Too few picks have finished to judge." } + nothing
        return "Of ${plural(r.finished, "finished pick")}, ${r.beatNifty} did better than NIFTY over the same days. " +
            "The average pick made ${Money.pct(r.average)}, NIFTY ${Money.pct(r.averageNifty)}. The worst made ${Money.pct(r.worst)}." + nothing
    }

    // ---- watches

    val intervals = listOf(1, 5, 15, 60, 240, 1440, 10080)

    fun every(minutes: Int): String = when {
        minutes == 1 -> "every minute"
        minutes == 60 -> "every hour"
        minutes == 1440 -> "every day"
        minutes == 10080 -> "every week"
        minutes % 1440 == 0 -> "every ${minutes / 1440} days"
        minutes % 60 == 0 -> "every ${minutes / 60} hours"
        else -> "every $minutes minutes"
    }

    fun loud(level: Int): String = when (level) {
        2 -> "Rings"
        1 -> "Quiet"
        else -> "Daily note only"
    }

    /** What a watch waits for, in a few words. */
    fun rule(w: Watch): String {
        fun n(key: String) = (w.rule[key] as? JsonPrimitive)?.doubleOrNull
        fun s(key: String) = (w.rule[key] as? JsonPrimitive)?.contentOrNull.orEmpty()
        fun short(v: Double?) = Money.num(v, if (v != null && v % 1.0 != 0.0) 1 else 0)
        return when (w.kind) {
            "trend" -> {
                val to = (w.rule["to"] as? JsonArray).orEmpty().mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
                "Turns to ${list(to.map { lower(trend(it)) })}"
            }
            "price" -> "${upper(s("op"))} ${Money.num(n("value"), 2)}"
            "move" -> "Moves ${short(n("pct"))}% in a day"
            "odd_move" -> "Moves ${short(n("times"))} times its usual day"
            "volume" -> "Trades ${short(n("times"))} times its usual volume"
            "news" -> if (s("bad_only") == "true") "Only bad news" else "Any news"
            "results" -> "${short(n("days"))} days before results"
            "driver" -> "Moves ${short(n("pct"))}% within ${short(n("days"))} days"
            "agent" -> s("prompt")
            else -> w.kindName
        }
    }
}
