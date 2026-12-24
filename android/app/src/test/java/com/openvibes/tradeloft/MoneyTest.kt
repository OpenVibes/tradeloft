package com.openvibes.tradeloft

import com.openvibes.tradeloft.logic.Money
import com.openvibes.tradeloft.logic.realMinus
import org.junit.Assert.assertEquals
import org.junit.Test

class MoneyTest {
    @Test fun `rupees are grouped the Indian way`() {
        assertEquals("₹1,23,456.00", Money.money(123456.0, "INR"))
        assertEquals("₹1,23,456", Money.price(123456.0, "INR"))
        assertEquals("₹12,34,56,789", Money.money(123456789.0, "INR", 0))
        assertEquals("₹5,065.29", Money.price(5065.29, "INR"))
        assertEquals("₹999.50", Money.price(999.5, "INR"))
        assertEquals("−₹1,000", Money.money(-1000.0, "INR", 0))
    }

    @Test fun `dollars by thousands`() {
        assertEquals("$123,456.70", Money.money(123456.7, "USD"))
        assertEquals("$189.05", Money.price(189.05, "USD"))
        assertEquals("₹0.0003021", Money.price(0.00030214, "INR"))
        assertEquals("$0.000003260", Money.price(3.26e-6, "USD"))
        assertEquals("€12.00", Money.price(12.0, "EUR"))
        assertEquals("USDT 0.1910", Money.price(0.191, "USDT", "crypto"))
        assertEquals("₹0.85", Money.price(0.85, "INR"))
        assertEquals("€1,234.50", Money.money(1234.5, "EUR"))
    }

    @Test fun `an index has points and a rate is a percentage`() {
        assertEquals("25,526.00", Money.price(25526.0, "INR", "index"))
        assertEquals("4.27%", Money.price(4.27, "USD", "rate"))
    }

    @Test fun `large sums in crore, or in billions`() {
        assertEquals("₹73,864 crore", Money.big(738639278630.679, "INR"))
        assertEquals("₹2.5 crore", Money.big(2.5e7, "INR"))
        assertEquals("₹50,00,000", Money.big(5e6, "INR"))
        assertEquals("−₹120 crore", Money.big(-1.2e9, "INR"))
        assertEquals("$3.4 trillion", Money.big(3.4e12, "USD"))
        assertEquals("$12.0 million", Money.big(1.2e7, "USD"))
    }

    @Test fun `percentages always carry their sign`() {
        assertEquals("+5.3%", Money.pct(5.264))
        assertEquals("−0.4%", Money.pct(-0.42))
        assertEquals("0.0%", Money.pct(-0.01))
        assertEquals("0.0%", Money.pct(0.04))
        assertEquals("+14%", Money.pct(13.8, 0))
        assertEquals("–", Money.pct(null))
        assertEquals("–", Money.pct(Double.NaN))
    }

    @Test fun `signs are said as words`() {
        assertEquals("up 5.3 percent", Money.spoken(5.264))
        assertEquals("down 0.4 percent", Money.spoken(-0.42))
        assertEquals("unchanged", Money.spoken(0.01))
        assertEquals("no change known", Money.spoken(null))
    }

    @Test fun `figures in their own unit`() {
        assertEquals("36.4 times", Money.figure("pe", 36.386, "x", "INR"))
        assertEquals("0.05 times", Money.figure("debt_equity", 0.05, "x", "INR"))
        assertEquals("30.7%", Money.figure("roe", 30.71, "%", "INR"))
        assertEquals("over 100 times", Money.figure("cover", 2400.0, "x", "INR"))
        assertEquals("–", Money.figure("pe", null, "x", "INR"))
    }

    @Test fun `hyphens before numbers become minus signs`() {
        assertEquals("NIFTY is −0.4% (−3 points), a 52-week low", realMinus("NIFTY is -0.4% (-3 points), a 52-week low"))
        assertEquals("on 2026-12-15", realMinus("on 2026-12-15"))
    }
}
