package com.openvibes.tradeloft.logic

import com.openvibes.tradeloft.data.Holding
import com.openvibes.tradeloft.data.Portfolio
import com.openvibes.tradeloft.data.Quote
import java.math.BigDecimal
import java.math.RoundingMode

/** What is owned, in words and moved along with the prices. */
object Own {
    /** "60", "2.5", "1,00,000": as many decimals as there are, at most four. */
    fun count(q: Double): String {
        val places = BigDecimal(q).setScale(4, RoundingMode.HALF_UP).stripTrailingZeros().scale().coerceIn(0, 4)
        return Money.num(q, places)
    }

    /** Whole money with its sign: "+₹24,640", "−$12", "₹0". */
    fun gain(v: Double?, currency: String): String {
        val text = Money.money(v, currency, 0)
        return if (v != null && v >= 0.5) "+$text" else text
    }

    /** "+₹24,640, +16.7%" */
    fun gain(v: Double?, pct: Double?, currency: String): String = gain(v, currency) + if (pct == null) "" else ", " + Money.pct(pct)

    /** The server's answer with the prices that came in since: the same sums, moved along by the difference. */
    fun at(p: Portfolio, live: (Holding) -> Quote?): Portfolio {
        var moved = 0.0
        val holdings = p.holdings.map { h ->
            val old = h.quote?.price
            val quote = live(h)
            val worth = h.value
            if (old == null || worth == null || quote == null || quote.price == old) return@map h
            val by = (quote.price - old) * h.quantity
            moved += by * if (h.currency == p.total.currency) 1.0 else p.rate ?: 0.0
            val gain = h.gain?.plus(by)
            h.copy(
                quote = quote, value = worth + by, day = h.day?.plus(by), gain = gain,
                gainPct = if (gain != null && h.invested > 0) gain / h.invested * 100 else h.gainPct,
            )
        }
        if (moved == 0.0) return p.copy(holdings = holdings)
        val t = p.total
        val value = t.value + moved
        val day = t.day?.plus(moved)
        val gain = t.gain + moved
        return p.copy(
            holdings = holdings,
            total = t.copy(
                value = value, gain = gain, day = day,
                gainPct = if (t.invested > 0) gain / t.invested * 100 else t.gainPct,
                dayPct = if (day != null && value - day > 0) day / (value - day) * 100 else t.dayPct,
            ),
        )
    }

    val sorts = listOf("size" to "Largest first", "day" to "Moved most today", "best" to "Best gain first", "worst" to "Worst gain first", "name" to "By name")

    fun sorted(holdings: List<Holding>, by: String): List<Holding> = when (by) {
        "day" -> holdings.sortedByDescending { kotlin.math.abs(it.quote?.pct ?: 0.0) }
        "best" -> holdings.sortedByDescending { it.gainPct ?: -1e9 }
        "worst" -> holdings.sortedBy { it.gainPct ?: 1e9 }
        "name" -> holdings.sortedBy { it.name.lowercase() }
        else -> holdings.sortedByDescending { it.weight ?: -1.0 }
    }

    /** What a form's numbers come to, before anything is written down. [kind] is have, buy or sell; [has] is what is owned now. */
    fun sum(kind: String, quantity: Double?, price: Double?, charges: Double?, currency: String, has: Double?, average: Double?): String {
        val q = quantity ?: 0.0
        val p = price ?: 0.0
        if (q <= 0 || p <= 0) return if (kind == "have" && has != null) "Now: ${count(has)} at ${Money.money(average, currency)}." else ""
        val all = q * p + (charges ?: 0.0) * when (kind) { "buy" -> 1; "sell" -> -1; else -> 0 }
        val after = when {
            kind == "have" && has != null -> " This replaces what is written down about it now."
            kind == "sell" && has != null && q > has + 1e-9 -> " You only have ${count(has)}."
            kind == "sell" && has != null -> " ${count(has - q)} left."
            else -> ""
        }
        return "You ${if (kind == "sell") "got" else "paid"} ${Money.money(all, currency)}.$after"
    }

    /** What a broker's file was read as. */
    fun readAs(kind: String, new: Int, same: Int, differs: Int, problems: Int): String = listOfNotNull(
        if (new > 0) Words.plural(new, if (kind == "trades") "new trade" else "new holding") else null,
        if (same > 0) "$same already here" else null,
        if (differs > 0) "$differs that ${if (differs == 1) "differs" else "differ"} from what is written down" else null,
        if (problems > 0) "${Words.plural(problems, "line")} I couldn't read" else null,
    ).joinToString(", ").ifBlank { "Nothing in there looks like a holding" } + "."
}
