"""What a delivery (CNC) trade really costs in India, and the tax on the gain.

Statutory, equity delivery, per side unless noted (checked 2026-11-01):
  STT              0.1 % on buy and on sell, rounded to the rupee
  Stamp duty       0.015 % on the buy side only, rounded to the rupee
  Exchange charge  NSE 0.00307 % (from 1 Mar 2026), BSE 0.00375 % (group A/B)
  SEBI fee         Rs 10 a crore (0.0001 %)
  GST              18 % on brokerage + exchange charge + SEBI fee (and on DP fees quoted before GST)
  DP charge        per stock per day you SELL from demat, whatever the quantity (broker-specific)

Broker presets, from each broker's own pricing page on 2026-11-01. Brokers change these: check
yours, and use "custom" in .swing/config.json if it differs.
Tax (listed shares, STT paid; Budget 2026 left the rates unchanged): short-term (held 12 months
or less) 20 %; long-term 12.5 % on gains above Rs 1.25 lakh a financial year; plus 4 % cess
(and surcharge at high incomes). Frequent trading can be taxed as business income instead: ask
a tax professional. Nothing here is tax advice.
"""

import datetime as _dt
import math

STT = 0.001
STAMP_BUY = 0.00015
EXCHANGE = {"NSE": 0.0000307, "BSE": 0.0000375}
SEBI = 0.000001
GST = 0.18
STCG_RATE = 0.20
LTCG_RATE = 0.125
LTCG_EXEMPT = 125000.0
CESS = 0.04

BROKERS = {
    "zerodha": {"name": "Zerodha", "flat": 0.0, "pct": None, "min": None, "cap": None, "dp": 15.34,
                "source": "zerodha.com/charges: Rs 0 delivery; DP Rs 15.34 a scrip on sell incl. GST"},
    "dhan": {"name": "Dhan", "flat": 0.0, "pct": None, "min": None, "cap": None, "dp": round(12.5 * 1.18, 2),
             "source": "dhan.co/pricing: Rs 0 delivery; DP Rs 12.50 + GST"},
    "groww": {"name": "Groww", "flat": None, "pct": 0.001, "min": 5.0, "cap": 20.0, "dp": round(20.0 * 1.18, 2),
              "source": "groww.in/pricing: 0.1 % or Rs 20 (lower), min Rs 5; DP Rs 16.50 + Rs 3.50 CDSL + GST"},
    "angelone": {"name": "Angel One", "flat": None, "pct": 0.001, "min": 5.0, "cap": 20.0,
                 "dp": round(20.0 * 1.18, 2),
                 "source": "angelone.in: 0.1 % or Rs 20 (lower), min Rs 5; DP Rs 20 + GST"},
    "upstox": {"name": "Upstox", "flat": 20.0, "pct": None, "min": None, "cap": None, "dp": round(20.0 * 1.18, 2),
               "source": "upstox.com/brokerage-charges: Rs 20 an order; DP Rs 20 + GST"},
}


def broker(cfg):
    """The broker preset from config, or 'custom' built from brokerage_* / dp_inr keys."""
    key = (cfg.get("broker") or "zerodha").lower().replace(" ", "")
    if key in BROKERS:
        return dict(BROKERS[key], key=key)
    return {"key": "custom", "name": "custom", "flat": cfg.get("brokerage_flat_inr"),
            "pct": (cfg.get("brokerage_pct") or 0) / 100.0 if cfg.get("brokerage_pct") else None,
            "min": cfg.get("brokerage_min_inr"), "cap": cfg.get("brokerage_cap_inr"),
            "dp": float(cfg.get("dp_inr") or 15.34), "source": "your config"}


def brokerage(value, b):
    if b.get("flat") is not None and b.get("pct") is None:
        return float(b["flat"]) if value > 0 else 0.0
    x = value * (b.get("pct") or 0.0)
    if b.get("min") is not None:
        x = max(x, float(b["min"]))
    if b.get("cap") is not None:
        x = min(x, float(b["cap"]))
    return x


def leg(side, qty, price, b, exchange="NSE"):
    """Charges for one side of a delivery trade. side 'buy' or 'sell'."""
    value = qty * price
    brk = brokerage(value, b)
    stt = float(round(value * STT))
    exch = value * EXCHANGE.get(exchange, EXCHANGE["NSE"])
    sebi = value * SEBI
    stamp = float(round(value * STAMP_BUY)) if side == "buy" else 0.0
    gst = GST * (brk + exch + sebi)
    dp = float(b.get("dp") or 0.0) if side == "sell" and qty > 0 else 0.0
    total = brk + stt + exch + sebi + stamp + gst + dp
    return {"side": side, "value": value, "brokerage": round(brk, 2), "stt": stt, "exchange": round(exch, 2),
            "sebi": round(sebi, 2), "stamp": stamp, "gst": round(gst, 2), "dp": round(dp, 2),
            "total": round(total, 2)}


def round_trip(qty, buy, sell, b, exchange="NSE"):
    """Buy at `buy`, sell at `sell`: gross and net P&L after every charge."""
    lb, ls = leg("buy", qty, buy, b, exchange), leg("sell", qty, sell, b, exchange)
    gross = qty * (sell - buy)
    charges = lb["total"] + ls["total"]
    return {"gross": round(gross, 2), "charges": round(charges, 2), "net": round(gross - charges, 2),
            "buy": lb, "sell": ls}


def cost_pct(qty, price, b, exchange="NSE"):
    """Round-trip charges at a flat price, as a fraction of the position: the move you need to break even."""
    if qty <= 0 or price <= 0:
        return 0.0
    return round_trip(qty, price, price, b, exchange)["charges"] / (qty * price)


def long_term(buy_date, sell_date):
    """Held for more than 12 months: sold after the first anniversary of the buy date."""
    try:
        anniversary = buy_date.replace(year=buy_date.year + 1)
    except ValueError:  # 29 Feb
        anniversary = buy_date.replace(year=buy_date.year + 1, day=28)
    return sell_date > anniversary


def days_to_long_term(buy_date, today):
    try:
        anniversary = buy_date.replace(year=buy_date.year + 1)
    except ValueError:
        anniversary = buy_date.replace(year=buy_date.year + 1, day=28)
    return (anniversary - today).days + 1


def tax_estimate(gain, term, ltcg_used=0.0):
    """Rough tax on one gain: 20 % short-term, 12.5 % long-term above what is left of the
    Rs 1.25 lakh exemption, plus 4 % cess. A loss has no tax and can offset gains."""
    if gain <= 0:
        return {"tax": 0.0, "rate": 0.0, "note": "a loss: it can offset other capital gains this year"}
    if term == "long":
        taxable = max(0.0, gain - max(0.0, LTCG_EXEMPT - ltcg_used))
        tax = taxable * LTCG_RATE * (1 + CESS)
        return {"tax": round(tax, 2), "rate": LTCG_RATE,
                "note": "long-term: 12.5 %% above the Rs 1.25 lakh yearly exemption (taxable %.0f)" % taxable}
    tax = gain * STCG_RATE * (1 + CESS)
    return {"tax": round(tax, 2), "rate": STCG_RATE, "note": "short-term: 20 % + 4 % cess"}


def qty_for(budget_inr, price):
    return int(math.floor(budget_inr / price)) if price > 0 else 0


def fy_start(d):
    return _dt.date(d.year if d.month >= 4 else d.year - 1, 4, 1)
