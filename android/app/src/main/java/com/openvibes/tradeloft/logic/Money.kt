package com.openvibes.tradeloft.logic

import java.math.BigDecimal
import java.math.RoundingMode
import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.log10

/** Prices, sums and percentages in words. A missing number is a dash. */
object Money {
    const val NONE = "–"
    private const val MINUS = "−"

    /** 1,23,456 for rupees, 123,456 for everything else. */
    fun group(digits: String, indian: Boolean): String {
        if (digits.length <= 3) return digits
        val tail = digits.takeLast(3)
        val head = digits.dropLast(3)
        val size = if (indian) 2 else 3
        return head.reversed().chunked(size).joinToString(",").reversed() + "," + tail
    }

    fun num(v: Double?, decimals: Int = 1, indian: Boolean = true): String {
        if (v == null || !v.isFinite()) return NONE
        val text = BigDecimal(abs(v)).setScale(decimals, RoundingMode.HALF_UP).toPlainString()
        val whole = group(text.substringBefore('.'), indian)
        val rest = if (decimals > 0) "." + text.substringAfter('.') else ""
        val zero = text.all { it == '0' || it == '.' }
        return (if (v < 0 && !zero) MINUS else "") + whole + rest
    }

    private fun sign(currency: String) = when (currency) {
        "INR" -> "₹"
        "USD" -> "$"
        "EUR" -> "€"
        "GBP" -> "£"
        "" -> ""
        else -> "$currency "
    }

    fun money(v: Double?, currency: String, decimals: Int = 2): String {
        if (v == null || !v.isFinite()) return NONE
        val text = num(v, decimals, currency == "INR")
        return if (text.startsWith(MINUS)) MINUS + sign(currency) + text.drop(1) else sign(currency) + text
    }

    /** An index has points, not a currency; a rate is a percentage. From one lakh up the paise are noise, and a coin can cost 0.0000032. */
    fun price(v: Double?, currency: String, kind: String = "stock"): String {
        if (v == null || !v.isFinite()) return NONE
        val size = abs(v)
        val decimals = if (size >= 100_000) 0 else if (size > 0 && size < if (kind == "crypto") 1.0 else 0.1) (3 - floor(log10(size)).toInt()).coerceAtMost(12) else 2
        return when (kind) {
            "index" -> num(v, decimals, currency != "USD")
            "rate" -> num(v, 2) + "%"
            else -> money(v, currency, decimals)
        }
    }

    /** Large sums: crore for rupees, million to trillion for the rest. */
    fun big(v: Double?, currency: String): String {
        if (v == null || !v.isFinite()) return NONE
        val size = abs(v)
        fun part(unit: Double, word: String): String {
            val n = v / unit
            return money(n, currency, if (abs(n) < 100) 1 else 0) + " " + word
        }
        return when {
            currency == "INR" && size >= 1e7 -> part(1e7, "crore")
            currency == "INR" -> money(v, currency, 0)
            size >= 1e12 -> part(1e12, "trillion")
            size >= 1e9 -> part(1e9, "billion")
            size >= 1e6 -> part(1e6, "million")
            else -> money(v, currency, 0)
        }
    }

    /** Always with its sign: +5.3%, −0.4%. What rounds to nothing has none. */
    fun pct(v: Double?, decimals: Int = 1): String {
        if (v == null || !v.isFinite()) return NONE
        val text = num(v, decimals)
        val zero = text.all { it == '0' || it == '.' }
        return (if (v > 0 && !zero) "+" else "") + text + "%"
    }

    /** For a screen reader, which skips signs: "up 5.3 percent". */
    fun spoken(v: Double?, decimals: Int = 1): String = when {
        v == null || !v.isFinite() -> "no change known"
        num(v, decimals).all { it == '0' || it == '.' } -> "unchanged"
        else -> "${if (v > 0) "up" else "down"} ${num(abs(v), decimals)} percent"
    }

    /** A company figure in its own unit: "36.4 times", "30.7%", "₹73,864 crore". */
    fun figure(key: String, v: Double?, unit: String, currency: String): String = when {
        v == null || !v.isFinite() -> NONE
        unit == "money" -> big(v, currency)
        key == "cover" && v > 100 -> "over 100 times"
        unit == "x" -> num(v, if (key == "debt_equity") 2 else 1) + " times"
        unit.startsWith("%") -> num(v, 1) + unit
        unit.isBlank() -> num(v, 2)
        else -> num(v, 1) + " " + unit
    }
}

/** The server writes hyphens for minus signs. */
fun realMinus(text: String): String = MINUS_SIGN.replace(text) { it.groupValues[1] + "−" }

private val MINUS_SIGN = Regex("(^|[\\s(])-(?=\\d)")
