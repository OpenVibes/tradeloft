package com.openvibes.tradeloft.logic

import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.pow

object ChartMath {
    /** Round numbers inside [low]..[high], about [want] of them. */
    fun ticks(low: Double, high: Double, want: Int = 4): List<Double> {
        val span = high - low
        if (!span.isFinite() || span <= 0) return listOf(low)
        val rough = span / want
        val base = 10.0.pow(floor(log10(rough)))
        val step = listOf(1.0, 2.0, 2.5, 5.0, 10.0).map { it * base }.minBy { abs(it - rough) }
        val first = ceil(low / step)
        return generateSequence(first) { it + 1 }.map { it * step }.takeWhile { it <= high + step * 1e-6 }.toList()
    }

    /** One stretch of days in the same trend; [to] is included. */
    data class Stretch(val from: Int, val to: Int, val state: String)

    /** The trend strip for these [days], from its list of changes. */
    fun stretches(days: List<String>, changes: List<List<String>>): List<Stretch> {
        val out = mutableListOf<Stretch>()
        days.forEachIndexed { i, day ->
            val state = stateOn(day, changes)
            val before = out.lastOrNull()
            if (before != null && before.state == state) out[out.lastIndex] = before.copy(to = i) else out += Stretch(i, i, state)
        }
        return out
    }

    fun stateOn(day: String, changes: List<List<String>>): String = changes.lastOrNull { it.size == 2 && it[0] <= day }?.get(1) ?: "none"

    /** Which of [count] evenly spaced points lies under [x]. */
    fun indexAt(x: Float, width: Float, count: Int): Int =
        if (count < 2 || width <= 0f) 0 else (x / width * (count - 1) + 0.5f).toInt().coerceIn(0, count - 1)
}
