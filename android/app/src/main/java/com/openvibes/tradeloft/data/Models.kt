package com.openvibes.tradeloft.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/** Every shape the server sends (CONTRACT.md). Unknown fields are ignored, so the server can add some. */
val LoftJson = Json { ignoreUnknownKeys = true; coerceInputValues = true; explicitNulls = false }

@Serializable data class AuthState(
    @SerialName("needs_owner") val needsOwner: Boolean = false,
)

@Serializable data class User(val id: Int = 0, val email: String = "", val name: String = "", val role: String = "")
@Serializable data class Me(val user: User)
@Serializable data class Session(val token: String, val user: User)
@Serializable data class Problem(val detail: JsonElement? = null)

// ---- prices and stocks

@Serializable data class Quote(
    val price: Double,
    val prev: Double? = null,
    val change: Double? = null,
    val pct: Double? = null,
    val open: Double? = null,
    val high: Double? = null,
    val low: Double? = null,
    val volume: Double? = null,
    val at: String? = null,
    val source: String = "",
)

@Serializable data class Quotes(val quotes: Map<String, Quote?> = emptyMap())

/** What every list needs to name a stock and open it. */
@Serializable data class StockRef(val id: String, val symbol: String = "", val name: String = "")

@Serializable data class Instrument(
    val id: String,
    val symbol: String = "",
    val name: String = "",
    val kind: String = "stock",
    val market: String = "IN",
    val currency: String = "",
    val sector: String = "",
    val unit: String = "",
) {
    /** Indian companies: the only ones with a plan. */
    val canPlan get() = kind == "stock" && market == "IN"
}

@Serializable data class Early(val way: String = "", val since: String? = null, val text: String = "")
@Serializable data class Check(val key: String = "", val name: String = "", val way: String = "flat", val text: String = "")

@Serializable data class Trend(
    val state: String = "none",
    val word: String = "",
    val since: String? = null,
    val days: Int? = null,
    val move: Double? = null,
    @SerialName("for") val pointUp: Int = 0,
    val against: Int = 0,
    val early: Early? = null,
    val checks: List<Check> = emptyList(),
    val note: String = "",
)

@Serializable data class NewsCount(val up: Int = 0, val down: Int = 0, val flat: Int = 0)

@Serializable data class DateAhead(
    val id: String = "", val d: String, val kind: String = "", val title: String = "", val url: String = "",
    val name: String = "", val symbol: String = "",
)

/** An instrument with its price, trend and line; the watchlist adds the last fields, Today adds [text] and [times]. */
@Serializable data class Tile(
    val id: String,
    val symbol: String = "",
    val name: String = "",
    val kind: String = "stock",
    val market: String = "IN",
    val currency: String = "INR",
    val sector: String = "",
    val unit: String = "",
    val quote: Quote? = null,
    val trend: Trend? = null,
    val spark: List<Double?> = emptyList(),
    val past: Map<String, Double?> = emptyMap(),
    val note: String = "",
    val next: DateAhead? = null,
    val news: NewsCount? = null,
    val text: String = "",
    val times: Double? = null,
) {
    val instrument get() = Instrument(id, symbol, name, kind, market, currency, sector, unit)
}

@Serializable data class About(val id: String, val name: String = "", val symbol: String = "")

@Serializable data class Story(
    val n: Int,
    val title: String = "",
    val summary: String = "",
    val url: String = "",
    val source: String = "",
    val at: String? = null,
    val kind: String = "news",
    val copies: Int = 1,
    val event: String? = null,
    val lean: Int? = null,
    val why: String? = null,
    val about: List<About> = emptyList(),
)

@Serializable data class Reason(val text: String, val way: String = "", val size: Double = 0.0)

@Serializable data class Range(
    val low: Double? = null, val high: Double? = null,
    @SerialName("low_pct") val lowPct: Double? = null,
    @SerialName("high_pct") val highPct: Double? = null,
    @SerialName("a_year") val aYear: Boolean = false,
)

@Serializable data class Case(
    @SerialName("a_year") val aYear: Double = 0.0,
    val growth: Double? = null,
    @SerialName("price_paid") val pricePaid: Double? = null,
    val dividends: Double? = null,
    @SerialName("exit_pe") val exitPe: Double? = null,
    val worth: Double? = null,
)

@Serializable data class ThreeCases(val bad: Case = Case(), val middle: Case = Case(), val good: Case = Case())

@Serializable data class Needs(
    @SerialName("for_return") val forReturn: Double? = null,
    val growth: Double? = null,
    val had: Double? = null,
    @SerialName("exit_pe") val exitPe: Double? = null,
)

@Serializable data class Cases(val cases: ThreeCases = ThreeCases(), val needs: Needs = Needs(), val own: Boolean = false)

@Serializable data class Horizon(
    val h: String,
    val over: String = "",
    val kind: String = "odds",
    val lean: String = "flat",
    val word: String = "",
    val chance: Double? = null,
    val case: Cases? = null,
    val why: List<Reason> = emptyList(),
    val sure: String = "",
    val range: Range? = null,
)

@Serializable data class Horizons(val horizons: List<Horizon> = emptyList())

@Serializable data class Past(val pct: Double? = null, @SerialName("a_year") val aYear: Double? = null, val from: String? = null)
@Serializable data class Swing(@SerialName("now_pct") val nowPct: Double? = null, @SerialName("year_pct") val yearPct: Double? = null)
@Serializable data class Fall(val pct: Double? = null, val from: String? = null, val to: String? = null)
@Serializable data class Health(val key: String = "", val text: String = "", val ok: Boolean? = null, val value: Double? = null)

@Serializable data class View(
    val d: String = "",
    val price: Double? = null,
    val past: Map<String, Past?> = emptyMap(),
    val swing: Swing? = null,
    @SerialName("worst_fall") val worstFall: Fall? = null,
    val health: List<Health> = emptyList(),
    val horizons: List<Horizon> = emptyList(),
)

@Serializable data class Metric(val value: Double? = null, val label: String = "", val unit: String = "", val about: String = "")

@Serializable data class Period(
    val period: String, val sales: Double? = null, val profit: Double? = null, val cash: Double? = null,
)

@Serializable data class Company(
    val have: Boolean = false,
    val metrics: Map<String, Metric> = emptyMap(),
    val years: List<Period> = emptyList(),
    val quarters: List<Period> = emptyList(),
    val currency: String = "INR",
    val basis: String = "",
    val source: String = "",
    val note: String = "",
)

@Serializable data class Peer(
    val id: String, val symbol: String = "", val name: String = "", val currency: String = "INR", val quote: Quote? = null,
    val trend: String = "none",
)

@Serializable data class Explain(val text: String = "", val pct: Double? = null, val times: Double? = null, val stories: List<Story> = emptyList())

@Serializable data class Ripple(
    val driver: String = "", val name: String = "", val through: String = "",
    val beta: Double? = null, val lag: Int = 0, val why: String = "",
    @SerialName("week_pct") val weekPct: Double? = null,
    @SerialName("usual_pct") val usualPct: Double? = null,
)

@Serializable data class Duck(
    val n: Int,
    val id: String = "",
    val side: String = "for",
    val text: String = "",
    val metric: String? = null,
    @SerialName("metric_name") val metricName: String? = null,
    val unit: String? = null,
    val op: String? = null,
    val value: Double? = null,
    @SerialName("by_date") val byDate: String? = null,
    val horizon: String = "1Y",
    val weight: Int = 2,
    val url: String = "",
    val status: String = "open",
    val reading: Double? = null,
    val by: String = "",
    val symbol: String = "",
    val name: String = "",
) {
    val measured get() = !metric.isNullOrBlank()
}

@Serializable data class Alert(
    val n: Int,
    val at: String? = null,
    val level: String = "today",
    val kind: String = "",
    val id: String? = null,
    val symbol: String? = null,
    val name: String? = null,
    val title: String = "",
    val body: String = "",
    val link: String? = null,
    val read: Boolean = false,
)

@Serializable data class Alerts(val alerts: List<Alert> = emptyList(), val unread: Int = 0, val newest: Int = 0)

@Serializable data class Marks(val checked: Int = 0, val cited: Int = 0, val differs: Int = 0, val unproven: Int = 0)
@Serializable data class CollectionRef(val id: Int = 0, val slug: String = "", val name: String = "")
@Serializable data class Fact(
    val text: String = "", val url: String = "", val mark: String = "unproven", val value: JsonElement? = null, val ours: JsonElement? = null,
) {
    val oursNumber: Double? get() = (ours as? JsonPrimitive)?.doubleOrNull
}

@Serializable data class Source(val url: String = "", val title: String = "")
@Serializable data class Version(val version: Int, val by: String = "", val at: String? = null, val note: String = "")

@Serializable data class Page(
    val id: Int,
    val slug: String = "",
    val kind: String = "note",
    val title: String = "",
    val stocks: List<StockRef> = emptyList(),
    val status: String = "kept",
    val version: Int = 1,
    val by: String = "",
    @SerialName("updated_at") val updatedAt: String? = null,
    val marks: Marks = Marks(),
    val collections: List<CollectionRef> = emptyList(),
    val excerpt: String = "",
    val body: String = "",
    val facts: List<Fact> = emptyList(),
    val sources: List<Source> = emptyList(),
    val versions: List<Version> = emptyList(),
) {
    val isDraft get() = status == "draft"
}

@Serializable data class Pages(val pages: List<Page> = emptyList())
@Serializable data class OnePage(val page: Page)
@Serializable data class OldPage(
    val version: Int = 1, val title: String = "", val body: String = "", val facts: List<Fact> = emptyList(),
    val by: String = "", val at: String? = null, val note: String = "",
)

@Serializable data class Decision(
    val n: Int,
    val id: String = "",
    val symbol: String = "",
    val name: String = "",
    val at: String? = null,
    val call: String = "wait",
    val horizon: String = "1M",
    val price: Double? = null,
    val reason: String = "",
    @SerialName("wrong_if") val wrongIf: String = "",
    val sure: Int = 50,
    val due: Boolean = false,
    val lesson: String = "",
    @SerialName("since_pct") val sincePct: Double? = null,
    @SerialName("market_pct") val marketPct: Double? = null,
    val by: String = "",
)

@Serializable data class Decisions(val decisions: List<Decision> = emptyList())

@Serializable data class StockPage(
    val instrument: Instrument,
    val quote: Quote? = null,
    val trend: Trend = Trend(),
    val view: View? = null,
    val company: Company = Company(),
    val peers: List<Peer> = emptyList(),
    val explain: Explain = Explain(),
    val news: List<Story> = emptyList(),
    val ripple: List<Ripple> = emptyList(),
    val next: List<DateAhead> = emptyList(),
    val ducks: List<Duck> = emptyList(),
    @SerialName("on_lists") val onLists: List<Int> = emptyList(),
    val pages: List<Page> = emptyList(),
    val decisions: List<Decision> = emptyList(),
    @SerialName("why_it_matters") val whyItMatters: List<Ripple> = emptyList(),
    val notice: Notice? = null,
    val holding: Holding? = null,
)

/** The exchange's own warning about a stock: `watch` or `caution`. */
@Serializable data class Notice(val level: String = "", val text: String = "")

@Serializable data class Point(val t: Long, val c: Double)

@Serializable data class Chart(
    val id: String = "",
    val span: String = "",
    val currency: String = "",
    val live: Boolean = false,
    /** Each is [day, open, high, low, close, volume]. */
    val bars: List<JsonArray> = emptyList(),
    val s50: List<Double?> = emptyList(),
    val s200: List<Double?> = emptyList(),
    /** Changes of trend: [day, state]. */
    val strip: List<List<String>> = emptyList(),
    val points: List<Point> = emptyList(),
    val prev: Double? = null,
) {
    val days: List<String> get() = bars.map { (it[0] as JsonPrimitive).contentOrNull.orEmpty() }
    val closes: List<Double> get() = bars.map { (it[4] as JsonPrimitive).doubleOrNull ?: Double.NaN }
}

@Serializable data class PlanOdds(
    @SerialName("target_first") val targetFirst: Double? = null,
    @SerialName("stop_first") val stopFirst: Double? = null,
    val neither: Double? = null,
    @SerialName("with_trend") val withTrend: PlanOdds? = null,
    val note: String = "",
)

@Serializable data class Plan(
    val setup: String = "",
    val label: String = "",
    val trigger: Double = 0.0,
    val stop: Double = 0.0,
    val target: Double = 0.0,
    val risk: Double = 0.0,
    val r: Double? = null,
    @SerialName("stop_rule") val stopRule: String = "",
    @SerialName("valid_until") val validUntil: String? = null,
    @SerialName("holding_days") val holdingDays: Int? = null,
    @SerialName("risk_pct") val riskPct: Double? = null,
    val quantity: Int = 0,
    val capital: Double = 0.0,
    @SerialName("puts_in") val putsIn: Double = 0.0,
    @SerialName("loses_at_stop") val losesAtStop: Double = 0.0,
    @SerialName("makes_at_target") val makesAtTarget: Double = 0.0,
    @SerialName("charges_pct") val chargesPct: Double? = null,
    val odds: PlanOdds? = null,
    @SerialName("setup_today") val setupToday: Boolean = false,
)

// ---- today and the market

@Serializable data class MarketSession(val state: String = "", val label: String = "", @SerialName("next_open") val nextOpen: String? = null)
@Serializable data class Regime(val label: String = "", val text: String = "")

@Serializable data class TurnedStock(
    val id: String, val name: String = "", val symbol: String = "", val d: String = "", val was: String = "none",
    val state: String = "none", val word: String = "", val price: Double? = null,
)

@Serializable data class DraftRef(
    val id: Int, val slug: String = "", val title: String = "", val kind: String = "", val by: String = "", val at: String? = null,
)

@Serializable data class DriverLink(
    val target: String = "", val name: String = "", val beta: Double? = null,
    val lag: Int = 0, val why: String = "", val direct: Boolean = true,
    @SerialName("usual_pct") val usualPct: Double? = null,
)

@Serializable data class Driver(
    val id: String, val name: String = "", val kind: String = "", val unit: String = "", val quote: Quote? = null,
    @SerialName("week_pct") val weekPct: Double? = null, val links: List<DriverLink> = emptyList(),
)

@Serializable data class TaskNote(val at: String? = null, val text: String = "", val by: String = "")
@Serializable data class Made(val kind: String = "page", val id: Int = 0, val slug: String = "", val title: String = "")

@Serializable data class AgentTask(
    val id: Int,
    val prompt: String = "",
    val kind: String = "",
    val stocks: List<StockRef> = emptyList(),
    val agent: String = "",
    val status: String = "queued",
    val worker: String? = null,
    val notes: List<TaskNote> = emptyList(),
    val summary: String = "",
    val made: List<Made> = emptyList(),
    val by: String = "",
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("started_at") val startedAt: String? = null,
    @SerialName("finished_at") val finishedAt: String? = null,
) {
    val isOpen get() = status == "queued" || status == "working"
}

@Serializable data class Worker(val name: String = "", val agents: List<String> = emptyList(), val here: Boolean = false)
@Serializable data class Tasks(val tasks: List<AgentTask> = emptyList(), val workers: List<Worker> = emptyList())
@Serializable data class OneTask(val task: AgentTask)

@Serializable data class Today(
    val since: String? = null,
    val session: MarketSession = MarketSession(),
    val regime: Regime = Regime(),
    val tape: List<Tile> = emptyList(),
    val turns: List<TurnedStock> = emptyList(),
    val moved: List<Tile> = emptyList(),
    val news: List<Story> = emptyList(),
    val coming: List<DateAhead> = emptyList(),
    val alerts: List<Alert> = emptyList(),
    val drafts: List<DraftRef> = emptyList(),
    val slipping: List<Duck> = emptyList(),
    val drivers: List<Driver> = emptyList(),
    val following: Int = 0,
    val quiet: Int = 0,
    val tasks: List<AgentTask> = emptyList(),
    val portfolio: OwnBrief? = null,
)

// ---- the portfolio

/** The same money in the stock's index on the same days. */
@Serializable data class Beside(
    val since: String = "", val market: String = "",
    @SerialName("yours_pct") val yoursPct: Double? = null,
    @SerialName("market_pct") val marketPct: Double? = null,
)

/** One stock that is owned. Money is in its own currency; [weight] is its share of the whole. */
@Serializable data class Holding(
    val id: String,
    val symbol: String = "",
    val name: String = "",
    val kind: String = "stock",
    val market: String = "IN",
    val currency: String = "INR",
    val sector: String = "",
    val quote: Quote? = null,
    val trend: Trend? = null,
    val quantity: Double = 0.0,
    val average: Double = 0.0,
    val invested: Double = 0.0,
    val value: Double? = null,
    val day: Double? = null,
    val gain: Double? = null,
    @SerialName("gain_pct") val gainPct: Double? = null,
    val dividends: Double = 0.0,
    val since: String? = null,
    val beside: Beside? = null,
    val weight: Double? = null,
    val next: DateAhead? = null,
    val notice: Notice? = null,
    val trades: List<Trade> = emptyList(),
    /** The currency of [quote]. A coin is priced in dollars, and its sums are in what was paid: [fx] turns one into the other, [fxTotal] into the portfolio's. */
    val quoted: String = "",
    val fx: Double = 1.0,
    @SerialName("fx_total") val fxTotal: Double? = null,
    val paid: List<Paid> = emptyList(),
) {
    val coin get() = kind == "crypto"
    val instrument get() = Instrument(id, symbol, name, kind, market, quoted.ifBlank { currency }, sector)
}

/** What was given for a coin, exactly as it was written down. */
@Serializable data class Paid(val currency: String = "INR", val amount: Double = 0.0)

@Serializable data class Currency(val code: String, val name: String = "")
@Serializable data class Coins(val coins: List<Instrument> = emptyList(), val currencies: List<Currency> = emptyList())

/** One coin costs [here] in the currency that was asked for. */
@Serializable data class CoinPrice(val price: Double? = null, val here: Double? = null)

@Serializable data class OwnTotal(
    val currency: String = "INR",
    val count: Int = 0,
    val value: Double = 0.0,
    val invested: Double = 0.0,
    val gain: Double = 0.0,
    @SerialName("gain_pct") val gainPct: Double? = null,
    val day: Double? = null,
    @SerialName("day_pct") val dayPct: Double? = null,
    val booked: Double = 0.0,
    val dividends: Double = 0.0,
)

@Serializable data class Weight(val name: String = "", val currency: String = "", val value: Double = 0.0, val weight: Double = 0.0)
@Serializable data class OwnFact(val kind: String = "", val text: String = "", val ids: List<String> = emptyList())

@Serializable data class SoldStock(
    val id: String, val symbol: String = "", val name: String = "", val kind: String = "stock", val currency: String = "INR", val quantity: Double = 0.0,
    val gain: Double = 0.0, @SerialName("gain_pct") val gainPct: Double? = null, val last: String = "", val all: Boolean = false,
)

/** [rate] is what one dollar costs, when dollars had to be turned into rupees for the total. */
@Serializable data class Portfolio(
    val total: OwnTotal = OwnTotal(),
    val holdings: List<Holding> = emptyList(),
    val sectors: List<Weight> = emptyList(),
    val currencies: List<Weight> = emptyList(),
    val rate: Double? = null,
    val facts: List<OwnFact> = emptyList(),
    val sold: List<SoldStock> = emptyList(),
    val `when`: String = "",
    /** How many stocks and coins there are, whichever part this is, and the sums of both when it is everything. */
    val has: Map<String, Int> = emptyMap(),
    val parts: Map<String, OwnTotal> = emptyMap(),
)

/** Each point: the day, what it was worth, what was paid, and the same money in [market]. */
@Serializable data class OwnHistory(val currency: String = "INR", val market: String = "", val points: List<JsonArray> = emptyList())

@Serializable data class Mover(val id: String, val symbol: String = "", val name: String = "", val day: Double = 0.0, val currency: String = "INR", val quote: Quote? = null)

/** The portfolio in a few numbers, for Today. */
@Serializable data class OwnBrief(
    val currency: String = "INR", val count: Int = 0, val value: Double = 0.0, val gain: Double = 0.0,
    @SerialName("gain_pct") val gainPct: Double? = null, val day: Double? = null, @SerialName("day_pct") val dayPct: Double? = null,
    val `when`: String = "", val movers: List<Mover> = emptyList(),
)

/** A trade as it was written down. No [date] means it was owned already. [split] turns its shares into today's. */
@Serializable data class Trade(
    val n: Int, val id: String = "", val symbol: String = "", val name: String = "", val currency: String = "INR", val side: String = "buy",
    val date: String? = null, val quantity: Double = 0.0, val price: Double = 0.0, val charges: Double = 0.0, val note: String = "",
    val by: String = "", val split: Double = 1.0, val kind: String = "stock", val total: Double = 0.0,
)

@Serializable data class Trades(val trades: List<Trade> = emptyList())

/** One line of a broker's file, as the server understood it: `new`, `same`, `differs` or `problem`. */
@Serializable data class ReadLine(
    val text: String = "", val id: String? = null, val symbol: String = "", val name: String = "", val currency: String = "INR",
    val quantity: Double? = null, val price: Double? = null, val date: String? = null, val side: String = "buy", val state: String = "problem", val note: String = "",
)

@Serializable data class ReadIn(
    val kind: String = "", val rows: List<ReadLine> = emptyList(), val new: Int = 0, val same: Int = 0, val differs: Int = 0, val problems: Int = 0, val saved: Int = 0,
)

@Serializable data class Stories(val news: List<Story> = emptyList())

@Serializable data class Breadth(
    val up: Int = 0, val down: Int = 0, val same: Int = 0, val above200: Int? = null,
    val looked: Int = 0, val states: Map<String, Int> = emptyMap(),
)

@Serializable data class Sector(
    val id: String, val name: String = "", val quote: Quote? = null, val past: Map<String, Double?> = emptyMap(), val trend: String = "none",
)

@Serializable data class Movers(val up: List<Tile> = emptyList(), val down: List<Tile> = emptyList())
@Serializable data class Myth(val name: String = "", val claim: String = "", val beta: Double? = null)
@Serializable data class RippleTest(val tested: Int = 0, val held: Int = 0, val weeks: Int = 0, val span: String = "", val myths: List<Myth> = emptyList())

@Serializable data class Market(
    val session: MarketSession = MarketSession(),
    val tape: List<Tile> = emptyList(),
    val regime: Regime = Regime(),
    val breadth: Breadth? = null,
    val sectors: List<Sector> = emptyList(),
    val movers: Movers = Movers(),
    val drivers: List<Driver> = emptyList(),
    val ripple: RippleTest = RippleTest(),
    /** The day the prices belong to, in words: "today", "on 18 Dec". */
    val `when`: String = "",
)

@Serializable data class Found(
    val stocks: List<Instrument> = emptyList(), val pages: List<Page> = emptyList(),
    val collections: List<Collection> = emptyList(), val comparisons: List<Comparison> = emptyList(),
)

// ---- comparing

@Serializable data class Split(
    val years: Int = 3, val total: Double? = null, val profit: Double? = null,
    @SerialName("price_paid") val pricePaid: Double? = null, val dividends: Double? = null,
)

@Serializable data class CompareItem(
    val id: String,
    val symbol: String = "",
    val name: String = "",
    val kind: String = "stock",
    val market: String = "IN",
    val currency: String = "INR",
    val quote: Quote? = null,
    val trend: Trend? = null,
    val horizons: List<Horizon> = emptyList(),
    val swing: Swing? = null,
    @SerialName("worst_fall") val worstFall: Fall? = null,
    val health: List<Health> = emptyList(),
    val split: Split? = null,
) {
    val instrument get() = Instrument(id, symbol, name, kind, market, currency)
}

@Serializable data class Best(val id: String? = null, val why: String = "")
@Serializable data class FigureRow(
    val key: String = "", val label: String = "", val unit: String = "", val about: String = "", val values: Map<String, Double?> = emptyMap(),
)

@Serializable data class Pair2(val a: String, val b: String, val r: Double? = null)
@Serializable data class Correlation(val pairs: List<Pair2> = emptyList(), val note: String = "")
@Serializable data class Lines(
    val start: String? = null, val shortened: Boolean = false,
    /** For each stock, [day, percent] pairs. */
    val series: Map<String, List<JsonArray>> = emptyMap(),
)

@Serializable data class Compared(
    val ids: List<String> = emptyList(),
    val items: List<CompareItem> = emptyList(),
    val best: Map<String, Best> = emptyMap(),
    val table: List<FigureRow> = emptyList(),
    val correlation: Correlation = Correlation(),
    val lines: Lines = Lines(),
    val span: String = "1Y",
    @SerialName("same_currency") val sameCurrency: Boolean = true,
)

@Serializable data class ComparedStock(
    val id: String, val symbol: String = "", val name: String = "", val then: Double? = null, val now: Double? = null,
    @SerialName("since_pct") val sincePct: Double? = null,
)

@Serializable data class Cell(val q: String = "", val id: String = "", val text: String = "", val url: String? = null, val by: String = "")

@Serializable data class Comparison(
    val id: Int,
    val name: String = "",
    val question: String = "",
    val stocks: List<ComparedStock> = emptyList(),
    val cells: List<Cell> = emptyList(),
    val verdict: String = "",
    @SerialName("verdict_by") val verdictBy: String? = null,
    val picks: Map<String, String> = emptyMap(),
    val status: String = "kept",
    val by: String = "",
    @SerialName("updated_at") val updatedAt: String? = null,
    val live: Compared? = null,
)

@Serializable data class Comparisons(val comparisons: List<Comparison> = emptyList())
@Serializable data class OneComparison(val comparison: Comparison)

// ---- picks

@Serializable data class NearMiss(val id: String, val symbol: String = "", val name: String = "", val missing: String = "")

/** What today's prices already did to a plan: `off` or `in` its entry. */
@Serializable data class PickNow(val state: String = "", val text: String = "")

@Serializable data class Pick(
    val id: String,
    val symbol: String = "",
    val name: String = "",
    val sector: String = "",
    val price: Double? = null,
    val now: PickNow? = null,
    val why: List<String> = emptyList(),
    val against: List<String> = emptyList(),
    @SerialName("wrong_if") val wrongIf: List<String> = emptyList(),
    val trend: String = "none",
    val chance: Double? = null,
    val quote: Quote? = null,
    val plan: Plan? = null,
    val spark: List<Double?> = emptyList(),
)

@Serializable data class RecordItem(
    val n: Int, val d: String = "", val lens: String = "", val id: String = "", val symbol: String = "", val name: String = "",
    val price: Double? = null, val status: String = "", @SerialName("closed_on") val closedOn: String? = null,
    val result: Double? = null, @SerialName("bench_result") val benchResult: Double? = null, @SerialName("now_pct") val nowPct: Double? = null,
)

@Serializable data class PickRecord(
    val made: Int = 0, val finished: Int = 0, @SerialName("beat_nifty") val beatNifty: Int = 0,
    val average: Double? = null, @SerialName("average_nifty") val averageNifty: Double? = null, val worst: Double? = null,
    val days: Int = 0, @SerialName("days_with_nothing") val daysWithNothing: Int = 0, val enough: Boolean = false, val note: String = "",
    val items: List<RecordItem> = emptyList(),
)

@Serializable data class Picks(
    val lens: String = "swing",
    val name: String = "",
    val d: String = "",
    val regime: Regime? = null,
    val looked: Int = 0,
    @SerialName("why_none") val whyNone: String = "",
    val near: List<NearMiss> = emptyList(),
    /** Each gate with how many passed: [words, count]. */
    val funnel: List<JsonArray> = emptyList(),
    val picks: List<Pick> = emptyList(),
    val record: PickRecord? = null,
) {
    val gates: List<Pair<String, Int>>
        get() = funnel.mapNotNull { row ->
            val words = (row.getOrNull(0) as? JsonPrimitive)?.contentOrNull ?: return@mapNotNull null
            val count = (row.getOrNull(1) as? JsonPrimitive)?.doubleOrNull ?: return@mapNotNull null
            words to count.toInt()
        }
}

@Serializable data class Screened(
    val id: String, val symbol: String = "", val name: String = "", val sector: String = "", val trend: String = "none",
    val setups: List<String> = emptyList(), val close: Double? = null, val figures: Map<String, Double?> = emptyMap(),
)

@Serializable data class ScreenResult(
    val count: Int = 0, val of: Int = 0, @SerialName("with_figures") val withFigures: Int = 0,
    @SerialName("scanned_at") val scannedAt: String? = null, val items: List<Screened> = emptyList(),
)

// ---- lists, watches, research

@Serializable data class StockList(val id: Int, val name: String = "", val count: Int = 0)
@Serializable data class StockLists(val lists: List<StockList> = emptyList())
@Serializable data class OneList(val list: StockList)
@Serializable data class ListPage(val list: StockList, val items: List<Tile> = emptyList(), val session: MarketSession = MarketSession(), val `when`: String = "")

@Serializable data class Watch(
    val id: Int,
    val name: String = "",
    val kind: String = "",
    @SerialName("kind_name") val kindName: String = "",
    val targets: List<String> = emptyList(),
    @SerialName("target_names") val targetNames: List<String> = emptyList(),
    val rule: JsonObject = JsonObject(emptyMap()),
    @SerialName("every_minutes") val everyMinutes: Int = 15,
    val loud: Int = 1,
    val once: Boolean = false,
    val on: Boolean = true,
    @SerialName("last_at") val lastAt: String? = null,
    @SerialName("last_note") val lastNote: String = "",
    val fired: Int = 0,
)

@Serializable data class Watches(val watches: List<Watch> = emptyList())
@Serializable data class OneWatch(val watch: Watch)
@Serializable data class WatchKind(val name: String = "", val about: String = "", val rule: JsonObject = JsonObject(emptyMap()), val every: Int = 15)
@Serializable data class Guide(@SerialName("watch_kinds") val watchKinds: Map<String, WatchKind> = emptyMap())

@Serializable data class Collection(
    val id: Int, val slug: String = "", val name: String = "", val about: String = "",
    val pages: Int = 0, val comparisons: Int = 0, val stocks: Int = 0,
)

@Serializable data class Collections(val collections: List<Collection> = emptyList())

@Serializable data class CollectionPage(
    val id: Int, val slug: String = "", val name: String = "", val about: String = "",
    val pages: List<Page> = emptyList(), val comparisons: List<Comparison> = emptyList(), val stocks: List<Tile> = emptyList(),
)

@Serializable data class OneCollection(val collection: CollectionPage)

@Serializable data class Activity(
    val id: Int, val at: String? = null, val who: String = "", val text: String = "",
    @SerialName("can_undo") val canUndo: Boolean = false, val undone: Boolean = false,
)

@Serializable data class Activities(val activity: List<Activity> = emptyList())

@Serializable data class Provider(
    val id: String, val name: String = "", val gives: List<String> = emptyList(), val about: String = "",
    val on: Boolean = false,
    val state: String = "", @SerialName("ok_at") val okAt: String? = null, val error: String = "",
    @SerialName("calls_today") val callsToday: Int = 0,
)

@Serializable data class Providers(val providers: List<Provider> = emptyList())
@Serializable data class Status(val version: String = "", val demo: Boolean = false)

/** One line of `/events`: what kind of thing changed, and which. */
@Serializable data class LoftEvent(val kind: String = "", val ids: List<String> = emptyList(), val id: JsonElement? = null, val n: Int? = null)
