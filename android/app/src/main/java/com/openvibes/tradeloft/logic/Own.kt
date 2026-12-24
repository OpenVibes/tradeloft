package com.openvibes.tradeloft.logic

import com.openvibes.tradeloft.data.Holding
import com.openvibes.tradeloft.data.OwnTotal
import com.openvibes.tradeloft.data.Paid
import com.openvibes.tradeloft.data.Portfolio
import com.openvibes.tradeloft.data.Quote
import java.math.BigDecimal
import java.math.RoundingMode
import kotlin.math.abs

/** What is owned, in words and moved along with the prices. */
object Own {
    /** "60", "2.5", "1,00,000": as many decimals as there are, at most four. */
    fun count(q: Double): String {
        val places = BigDecimal(q).setScale(4, RoundingMode.HALF_UP).stripTrailingZeros().scale().coerceIn(0, 4)
        return Money.num(q, places)
    }

    /** "0.00015": a coin's amount to the eighth decimal, and further when there is almost nothing. */
    fun coins(q: Double): String {
        val most = if (q != 0.0 && abs(q) < 1e-6) 12 else 8
        return Money.num(q, BigDecimal(q).setScale(most, RoundingMode.HALF_UP).stripTrailingZeros().scale().coerceIn(0, most))
    }

    fun count(q: Double, kind: String): String = if (kind == "crypto") coins(q) else count(q)

    /** Whole rupees; other money keeps its cents while there is little of it. */
    fun sumOf(v: Double?, currency: String): String = Money.money(v, currency, if (currency != "INR" && v != null && abs(v) < 100) 2 else 0)

    /** What was given for a coin: "₹1,500 and USDT 20.50". */
    fun given(paid: List<Paid>): String = paid.joinToString(" and ") { Money.money(it.amount, it.currency, if (it.amount % 1.0 == 0.0) 0 else 2) }

    /** From here on a gain is one. */
    fun none(currency: String): Double = if (currency == "INR") 0.5 else 0.005

    /** Money with its sign: "+₹24,640", "−$12.20", "₹0". */
    fun gain(v: Double?, currency: String): String {
        val text = sumOf(v, currency)
        return if (v != null && v >= none(currency)) "+$text" else text
    }

    /** "+₹24,640, +16.7%" */
    fun gain(v: Double?, pct: Double?, currency: String): String = gain(v, currency) + if (pct == null) "" else ", " + Money.pct(pct)

    /** The server's answer with the prices that came in since: the same sums, moved along by the difference. */
    fun at(p: Portfolio, live: (Holding) -> Quote?): Portfolio {
        var moved = 0.0
        val movedIn = mutableMapOf("stocks" to 0.0, "crypto" to 0.0)
        val holdings = p.holdings.map { h ->
            val old = h.quote?.price
            val quote = live(h)
            val worth = h.value
            if (old == null || worth == null || quote == null || quote.price == old) return@map h
            val priced = (quote.price - old) * h.quantity
            val by = priced * h.fx
            val whole = priced * (h.fxTotal ?: if (h.currency == p.total.currency) 1.0 else p.rate ?: 0.0)
            moved += whole
            movedIn.merge(if (h.coin) "crypto" else "stocks", whole, Double::plus)
            val gain = h.gain?.plus(by)
            h.copy(
                quote = quote, value = worth + by, day = h.day?.plus(by), gain = gain,
                gainPct = if (gain != null && h.invested > 0) gain / h.invested * 100 else h.gainPct,
            )
        }
        if (movedIn.values.all { it == 0.0 }) return p.copy(holdings = holdings)
        return p.copy(holdings = holdings, total = p.total.by(moved), parts = p.parts.mapValues { (k, t) -> t.by(movedIn[k] ?: 0.0) })
    }

    private fun OwnTotal.by(moved: Double): OwnTotal {
        if (moved == 0.0) return this
        val value = value + moved
        val day = day?.plus(moved)
        val gain = gain + moved
        return copy(
            value = value, gain = gain, day = day,
            gainPct = if (invested > 0) gain / invested * 100 else gainPct,
            dayPct = if (day != null && value - day > 0) day / (value - day) * 100 else dayPct,
        )
    }

    val parts = listOf("all" to "Everything", "stocks" to "Stocks", "crypto" to "Crypto")

    val sorts = listOf("size" to "Largest first", "day" to "Moved most today", "best" to "Best gain first", "worst" to "Worst gain first", "name" to "By name")

    fun sorted(holdings: List<Holding>, by: String): List<Holding> = when (by) {
        "day" -> holdings.sortedByDescending { abs(it.quote?.pct ?: 0.0) }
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

    /** What the form for a coin comes to. [one] is what one costs now in the same [currency], [has] what is owned, [paid] what was given for that. */
    fun coinSum(kind: String, symbol: String, quantity: Double?, total: Double?, currency: String, one: Double?, has: Double?, paid: List<Paid>): String {
        val q = quantity ?: 0.0
        val t = total ?: 0.0
        val each = if (q > 0 && t > 0) t / q else null
        return listOfNotNull(
            each?.let { "You ${if (kind == "sell") "sold at" else "paid"} ${Money.price(it, currency, "crypto")} for one $symbol." },
            one?.let { "One $symbol is ${Money.price(it, currency, "crypto")} now" + (if (q > 0 && kind != "sell") ", so yours is worth ${Money.price(q * it, currency, "crypto")}" else "") + "." },
            if (each != null && one != null && one > 0 && (each / one > 15 || one / each > 15)) "That is far from today's price. Write the sum for all of it, not the price of one coin." else null,
            when {
                has == null -> null
                kind == "have" -> "This replaces what is written down about it now: ${coins(has)} $symbol for ${given(paid)}."
                kind == "sell" && q > has * (1 + 1e-9) -> "You only have ${coins(has)}."
                kind == "sell" && q > 0 -> "${coins(has - q)} $symbol left."
                else -> null
            },
        ).joinToString(" ")
    }

    /** What a broker's file was read as. */
    fun readAs(kind: String, new: Int, same: Int, differs: Int, problems: Int): String = listOfNotNull(
        if (new > 0) Words.plural(new, if (kind == "trades") "new trade" else "new holding") else null,
        if (same > 0) "$same already here" else null,
        if (differs > 0) "$differs that ${if (differs == 1) "differs" else "differ"} from what is written down" else null,
        if (problems > 0) "${Words.plural(problems, "line")} I couldn't read" else null,
    ).joinToString(", ").ifBlank { "Nothing in there looks like a holding" } + "."
}
