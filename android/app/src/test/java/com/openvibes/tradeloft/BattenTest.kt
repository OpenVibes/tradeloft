package com.openvibes.tradeloft

import com.openvibes.tradeloft.data.Case
import com.openvibes.tradeloft.data.Cases
import com.openvibes.tradeloft.data.Horizon
import com.openvibes.tradeloft.data.StockPage
import com.openvibes.tradeloft.data.ThreeCases
import com.openvibes.tradeloft.logic.Batten
import com.openvibes.tradeloft.logic.ChartMath
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class BattenTest {
    private fun odds(chance: Double) = Horizon("1M", chance = chance)
    private fun years(aYear: Double) = Horizon("5Y", case = Cases(ThreeCases(middle = Case(aYear = aYear))))

    @Test fun `a coin toss lies level and better odds rise`() {
        assertEquals(0f, Batten.lean(odds(50.0), "IN"), 0f)
        assertEquals(0.5f, Batten.lean(odds(53.5), "IN"), 1e-6f)
        assertEquals(-1f, Batten.lean(odds(20.0), "IN"), 0f)
        assertEquals(1f, Batten.lean(odds(80.0), "IN"), 0f)
    }

    @Test fun `long horizons lean against a fair return at home`() {
        assertEquals(0f, Batten.lean(years(11.0), "IN"), 0f)
        assertTrue(Batten.lean(years(11.0), "US") > 0)
        assertEquals(-1f, Batten.lean(years(-20.0), "IN"), 0f)
        assertEquals(0f, Batten.lean(Horizon("10Y"), "IN"), 0f)
    }

    @Test fun `the sample stays inside its room`() {
        val leans = sample<StockPage>("stock").view!!.horizons.map { Batten.lean(it, "IN") }
        assertEquals(6, leans.size)
        assertTrue(leans.all { it in -1f..1f })
    }

    @Test fun `the strip passes through every point`() {
        val xs = floatArrayOf(0f, 10f, 20f, 30f, 40f, 50f)
        val ys = floatArrayOf(3f, -4f, 8f, 0f, 1f, 9f)
        val curve = Batten.Curve(xs, ys)
        xs.indices.forEach { assertEquals(ys[it], curve.at(xs[it]), 1e-3f) }
    }

    @Test fun `it bends without a kink`() {
        val xs = floatArrayOf(0f, 10f, 20f, 30f)
        val curve = Batten.Curve(xs, floatArrayOf(0f, 8f, -5f, 2f))
        val e = 0.01f
        for (x in xs) {
            val before = (curve.at(x) - curve.at(x - e)) / e
            val after = (curve.at(x + e) - curve.at(x)) / e
            assertTrue("at $x: $before, $after", abs(before - after) < 0.05f)
        }
    }

    @Test fun `straight points give a straight strip, past the ends too`() {
        val curve = Batten.Curve(floatArrayOf(0f, 1f, 2f, 3f), floatArrayOf(0f, 2f, 4f, 6f))
        assertEquals(3f, curve.at(1.5f), 1e-4f)
        assertEquals(-2f, curve.at(-1f), 1e-4f)
        assertEquals(8f, curve.at(4f), 1e-4f)
    }

    @Test fun `one point is a level strip`() = assertEquals(5f, Batten.Curve(floatArrayOf(1f), floatArrayOf(5f)).at(40f), 0f)

    @Test fun `the trend strip covers every day once`() {
        val days = listOf("2026-01-01", "2026-01-02", "2026-01-05", "2026-01-06")
        val got = ChartMath.stretches(days, listOf(listOf("2025-06-01", "up"), listOf("2026-01-05", "down")))
        assertEquals(listOf(ChartMath.Stretch(0, 1, "up"), ChartMath.Stretch(2, 3, "down")), got)
        assertEquals("none", ChartMath.stateOn("2020-01-01", listOf(listOf("2025-06-01", "up"))))
    }

    @Test fun `ticks are round and a finger finds the nearest day`() {
        assertEquals(listOf(4000.0, 4500.0, 5000.0), ChartMath.ticks(3900.0, 5100.0, 3))
        assertEquals(0, ChartMath.indexAt(-5f, 100f, 11))
        assertEquals(5, ChartMath.indexAt(52f, 100f, 11))
        assertEquals(10, ChartMath.indexAt(400f, 100f, 11))
    }
}
