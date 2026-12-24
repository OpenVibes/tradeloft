package com.openvibes.tradeloft.logic

import com.openvibes.tradeloft.data.Horizon

/** The shape of a view: a thin strip of wood held at a few points bends as little as it can, which is a natural cubic spline. */
object Batten {
    /** What a fair yearly return is taken to be, so that a long horizon can lean either way. */
    private fun fair(market: String) = when (market) {
        "IN" -> 11.0
        "US" -> 8.5
        else -> 7.0
    }

    fun known(h: Horizon): Boolean = h.chance != null || h.case != null

    /** From -1 to 1: odds against a coin toss, or the middle case against a fair return. */
    fun lean(h: Horizon, market: String): Float {
        val chance = h.chance
        val case = h.case
        val raw = when {
            chance != null -> (chance - 50) / 7
            case != null -> (case.cases.middle.aYear - fair(market)) / 13
            else -> 0.0
        }
        return raw.coerceIn(-1.0, 1.0).toFloat()
    }

    /** The strip through these points, read at any x. Beyond the ends it runs on straight. */
    class Curve(private val xs: FloatArray, private val ys: FloatArray) {
        private val last = xs.size - 1
        private val bend = bends()
        private val startSlope: Float
        private val endSlope: Float

        init {
            if (last >= 1) {
                val first = xs[1] - xs[0]
                startSlope = (ys[1] - ys[0]) / first - first * bend[1] / 6
                val end = xs[last] - xs[last - 1]
                endSlope = (ys[last] - ys[last - 1]) / end + end * bend[last - 1] / 6
            } else {
                startSlope = 0f
                endSlope = 0f
            }
        }

        fun at(x: Float): Float {
            if (last < 1) return ys.firstOrNull() ?: 0f
            if (x <= xs[0]) return ys[0] + startSlope * (x - xs[0])
            if (x >= xs[last]) return ys[last] + endSlope * (x - xs[last])
            var i = 0
            while (x > xs[i + 1]) i++
            val h = xs[i + 1] - xs[i]
            val a = (xs[i + 1] - x) / h
            val b = (x - xs[i]) / h
            return a * ys[i] + b * ys[i + 1] + ((a * a * a - a) * bend[i] + (b * b * b - b) * bend[i + 1]) * h * h / 6
        }

        /** Second derivatives at the points; zero at both ends, because nothing holds the strip there. */
        private fun bends(): FloatArray {
            val m = FloatArray(xs.size)
            if (last < 2) return m
            val diagonal = FloatArray(xs.size)
            val right = FloatArray(xs.size)
            for (i in 1 until last) {
                val h0 = xs[i] - xs[i - 1]
                val h1 = xs[i + 1] - xs[i]
                diagonal[i] = 2 * (h0 + h1)
                right[i] = 6 * ((ys[i + 1] - ys[i]) / h1 - (ys[i] - ys[i - 1]) / h0)
                if (i > 1) {
                    val w = h0 / diagonal[i - 1]
                    diagonal[i] -= w * h0
                    right[i] -= w * right[i - 1]
                }
            }
            for (i in last - 1 downTo 1) {
                val h1 = xs[i + 1] - xs[i]
                m[i] = (right[i] - h1 * m[i + 1]) / diagonal[i]
            }
            return m
        }
    }
}
