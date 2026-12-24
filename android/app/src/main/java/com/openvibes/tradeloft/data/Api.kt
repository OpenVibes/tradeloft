package com.openvibes.tradeloft.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.last
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.net.URLEncoder
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume

/** [status] 0 means no answer at all. */
class ApiError(val status: Int, message: String) : IOException(message) {
    val signedOut get() = status == 401
}

const val UNREACHABLE = "Can't reach the server. Is this phone on the same private network?"

/** The server's answer, without the copy that may come before it. */
suspend fun <T> Flow<Kept<T>>.latest(): T = last().value

/** What was typed, made into the server's address. Null when it can't be one. */
fun tidyAddress(typed: String): String? {
    var text = typed.trim().trimEnd('/')
    if (text.isEmpty() || text.any { it.isWhitespace() }) return null
    if (!text.contains("://")) text = "http://$text"
    text = text.substringBefore('#').removeSuffix("/").removeSuffix("/mcp").removeSuffix("/app").trimEnd('/')
    return text.takeIf { it.toHttpUrlOrNull() != null }
}

fun strings(items: Iterable<String>) = JsonArray(items.map(::JsonPrimitive))

/** Tradeloft's REST API (`/api/v1`). Calls wait on Dispatchers.IO. [cache] keeps copies for reading offline. */
class Api(val base: String, private val token: String?, private val cache: Cache? = null) {

    // ---- account
    suspend fun authState(): AuthState = get("/auth/state")
    suspend fun login(email: String, password: String, device: String): Session =
        post("/auth/login") { put("email", email); put("password", password); put("device", device) }

    suspend fun register(email: String, password: String, name: String) {
        post<JsonObject>("/auth/register") { put("email", email); put("password", password); put("name", name) }
    }

    suspend fun me(): User = get<Me>("/auth/me").user
    suspend fun rename(name: String): User = patch<Me>("/auth/me") { put("name", name) }.user
    suspend fun changePassword(current: String, new: String) {
        post<JsonObject>("/auth/password") { put("current", current); put("new", new) }
    }

    suspend fun logout() { post<JsonObject>("/auth/logout") }

    // ---- today, market, search
    fun today(): Flow<Kept<Today>> = keep("/today")
    suspend fun market(): Market = get("/market")
    suspend fun search(text: String): Found = get("/search?q=${enc(text)}")
    suspend fun guide(): Guide = get("/guide")

    // ---- stocks
    fun stock(id: String): Flow<Kept<StockPage>> = keep("/stocks/${enc(id)}")
    fun chart(id: String, span: String): Flow<Kept<Chart>> = keep("/stocks/${enc(id)}/chart?span=$span")
    suspend fun whatIf(id: String, growth: Int, exitPe: Int): List<Horizon> =
        get<Horizons>("/stocks/${enc(id)}/what-if?growth=$growth&exit_pe=$exitPe").horizons

    /** [levels] may hold entry, stop and target; what is missing the server chooses. */
    suspend fun plan(id: String, capital: Double, riskPct: Double, levels: Map<String, Double> = emptyMap()): Plan =
        get("/stocks/${enc(id)}/plan?capital=${plain(capital)}&risk_pct=${plain(riskPct)}" + levels.entries.joinToString("") { "&${it.key}=${plain(it.value)}" })

    suspend fun quotes(ids: kotlin.collections.Collection<String>): Map<String, Quote?> = get<Quotes>("/quotes?ids=${enc(ids.joinToString(","))}").quotes

    // ---- comparing
    suspend fun compare(ids: List<String>, span: String): Compared = get("/compare?stocks=${enc(ids.joinToString(","))}&span=$span")
    suspend fun comparisons(): List<Comparison> = get<Comparisons>("/comparisons").comparisons
    fun comparison(n: Int, span: String): Flow<Kept<OneComparison>> = keep("/comparisons/$n?span=$span")
    suspend fun saveComparison(body: JsonObject): Comparison = send<OneComparison>("POST", "/comparisons", body).comparison
    suspend fun editComparison(n: Int, body: JsonObject): Comparison = send<OneComparison>("PATCH", "/comparisons/$n", body).comparison
    suspend fun keepComparison(n: Int) { post<JsonObject>("/comparisons/$n/keep") }

    // ---- the portfolio
    fun portfolio(part: String): Flow<Kept<Portfolio>> = keep("/portfolio?part=$part")
    fun portfolioHistory(part: String): Flow<Kept<OwnHistory>> = keep("/portfolio/history?part=$part")
    suspend fun trades(stock: String = ""): List<Trade> = get<Trades>("/portfolio/trades" + if (stock.isBlank()) "" else "?stock=${enc(stock)}").trades
    suspend fun newsOnWhatIsOwned(part: String): List<Story> = get<Stories>("/news?about=portfolio:$part&limit=8").news

    // ---- coins: paid in one currency, priced in another
    suspend fun coins(text: String): Coins = get("/coins?q=${enc(text)}")
    suspend fun coinPrice(id: String, currency: String): CoinPrice = get("/coins/${enc(id)}?currency=$currency")

    /** Owned already when [side] is null, else a trade on [date]. [total] is all that was paid or got. */
    suspend fun coin(id: String, side: String?, quantity: Double, total: Double, currency: String, date: String, note: String) {
        val body = buildJsonObject {
            put("stock", id); put("quantity", quantity); put("total", total); put("currency", currency); put("note", note)
            if (side != null) { put("side", side); put("date", date) }
        }
        if (side == null) send<JsonObject>("PUT", "/portfolio/holdings", body) else send<JsonObject>("POST", "/portfolio/trades", body)
    }

    /** What is owned now, in place of what was written down before. */
    suspend fun own(stock: String, quantity: Double, average: Double, note: String) {
        send<JsonObject>("PUT", "/portfolio/holdings", buildJsonObject { put("stock", stock); put("quantity", quantity); put("average_price", average); put("note", note) })
    }

    /** A trade that happened: [side] is buy or sell. */
    suspend fun traded(stock: String, side: String, quantity: Double, price: Double, date: String, charges: Double, note: String) {
        post<JsonObject>("/portfolio/trades") {
            put("stock", stock); put("side", side); put("quantity", quantity); put("price", price); put("date", date); put("charges", charges); put("note", note)
        }
    }

    suspend fun editTrade(n: Int, body: JsonObjectBuilder.() -> Unit) { patch<JsonObject>("/portfolio/trades/$n", body) }
    suspend fun dropTrade(n: Int) = delete("/portfolio/trades/$n")
    suspend fun disown(stock: String) = delete("/portfolio/holdings/${enc(stock)}")

    /** Reads a broker's file ([file], base64) or lines. Nothing is written down before [save]. */
    suspend fun bringIn(text: String, file: String, save: Boolean = false, replace: Boolean = false): ReadIn =
        post("/portfolio/import") { put("text", text); put("file", file); put("save", save); put("replace", replace) }

    // ---- picks
    suspend fun picks(lens: String, capital: Int): Picks = get("/picks?lens=$lens&capital=$capital")
    suspend fun record(lens: String): PickRecord = get("/picks/record?lens=$lens")
    suspend fun screen(rules: Map<String, String>, sort: String): ScreenResult = post("/screen") {
        put("rules", buildJsonObject { rules.forEach { (k, v) -> put(k, v) } })
        put("sort", sort)
        put("limit", 40)
    }

    // ---- lists
    fun lists(): Flow<Kept<StockLists>> = keep("/lists")
    fun list(n: Int): Flow<Kept<ListPage>> = keep("/lists/$n")
    suspend fun newList(name: String): StockList = post<OneList>("/lists") { put("name", name) }.list
    suspend fun renameList(n: Int, name: String) { patch<JsonObject>("/lists/$n") { put("name", name) } }
    suspend fun dropList(n: Int) = delete("/lists/$n")
    suspend fun follow(id: String, list: Int, note: String = "") {
        post<JsonObject>("/follow") { put("stocks", strings(listOf(id))); put("list", list); if (note.isNotBlank()) put("note", note) }
    }

    suspend fun unfollow(id: String, list: Int) { post<JsonObject>("/unfollow") { put("stocks", strings(listOf(id))); put("list", list) } }
    suspend fun noteOn(list: Int, id: String, note: String) { patch<JsonObject>("/lists/$list/items/${enc(id)}") { put("note", note) } }

    // ---- watches and alerts
    suspend fun watches(): List<Watch> = get<Watches>("/watches").watches
    suspend fun addWatch(body: JsonObject): Watch = send<OneWatch>("POST", "/watches", body).watch
    suspend fun editWatch(id: Int, body: JsonObjectBuilder.() -> Unit): Watch = patch<OneWatch>("/watches/$id", body).watch
    suspend fun dropWatch(id: Int) = delete("/watches/$id")
    suspend fun alerts(since: Int = 0, limit: Int = 60, quiet: Boolean = false): Alerts = get("/alerts?since=$since&limit=$limit&quiet=$quiet")
    suspend fun readAlerts(numbers: List<Int>?) {
        post<JsonObject>("/alerts/read") { if (numbers != null) put("alerts", JsonArray(numbers.map { JsonPrimitive(it) })) }
    }

    // ---- research
    fun pages(): Flow<Kept<Pages>> = keep("/pages")
    fun page(ref: String): Flow<Kept<OnePage>> = keep("/pages/${enc(ref)}")
    suspend fun oldPage(ref: String, version: Int): OldPage = get("/pages/${enc(ref)}/versions/$version")
    suspend fun addPage(body: JsonObjectBuilder.() -> Unit): Page = post<OnePage>("/pages", body).page
    suspend fun editPage(ref: String, body: JsonObjectBuilder.() -> Unit): Page = patch<OnePage>("/pages/${enc(ref)}", body).page
    suspend fun collections(): List<Collection> = get<Collections>("/collections").collections
    fun collection(ref: String): Flow<Kept<OneCollection>> = keep("/collections/${enc(ref)}")
    suspend fun newCollection(name: String, about: String): CollectionPage =
        post<OneCollection>("/collections") { put("name", name); put("about", about) }.collection

    suspend fun editCollection(ref: String, name: String, about: String) { patch<JsonObject>("/collections/${enc(ref)}") { put("name", name); put("about", about) } }

    /** [kind] is page, comparison or stock. */
    suspend fun putIn(collection: String, kind: String, ref: String) {
        post<JsonObject>("/collections/${enc(collection)}/items") { put("kind", kind); put("ref", ref) }
    }

    suspend fun takeOut(collection: String, kind: String, ref: String) = delete("/collections/${enc(collection)}/items/$kind/${enc(ref)}")
    suspend fun addDuck(body: JsonObject) { send<JsonObject>("POST", "/ducks", body) }
    suspend fun editDuck(n: Int, body: JsonObjectBuilder.() -> Unit) { patch<JsonObject>("/ducks/$n", body) }
    suspend fun decisions(): List<Decision> = get<Decisions>("/decisions").decisions
    suspend fun decide(body: JsonObject) { send<JsonObject>("POST", "/decisions", body) }
    suspend fun lesson(n: Int, text: String) { post<JsonObject>("/decisions/$n/lesson") { put("text", text) } }

    /** [table] is pages, comparisons, collections, ducks or decisions. It goes to the trash. */
    suspend fun remove(table: String, n: Int) = delete("/$table/$n")
    suspend fun activity(): List<Activity> = get<Activities>("/activity").activity
    suspend fun undo(id: Int) { post<JsonObject>("/activity/$id/undo") }

    // ---- agents, sources
    suspend fun tasks(): Tasks = get("/tasks")
    suspend fun task(id: Int): AgentTask = get<OneTask>("/tasks/$id").task
    suspend fun ask(prompt: String, stocks: List<String>, agent: String): AgentTask =
        post<OneTask>("/tasks") { put("prompt", prompt); put("stocks", strings(stocks)); put("agent", agent) }.task

    suspend fun cancelTask(id: Int) { post<JsonObject>("/tasks/$id/cancel") }
    suspend fun providers(): List<Provider> = get<Providers>("/providers").providers
    suspend fun status(): Status = get("/status")

    /** Reads `/events` until the connection ends or the caller is cancelled. */
    suspend fun events(onOpen: () -> Unit, onEvent: (LoftEvent) -> Unit) = withContext(Dispatchers.IO) {
        val call = stream.newCall(request("GET", "/events", null))
        // A blocked read only ends when the call is cancelled, so cancellation has to reach the call.
        val watch = launch(Dispatchers.Default) {
            try {
                awaitCancellation()
            } finally {
                call.cancel()
            }
        }
        try {
            call.execute().use { response ->
                if (!response.isSuccessful) throw ApiError(response.code, "No live updates.")
                onOpen()
                val source = response.body?.source() ?: return@use
                while (true) {
                    val line = source.readUtf8Line() ?: break
                    if (line.startsWith("data:")) event(line.substringAfter(':'))?.let(onEvent)
                }
            }
        } catch (e: IOException) {
            ensureActive()
            throw e
        } finally {
            watch.cancel()
        }
    }

    // ---- plumbing
    private suspend inline fun <reified T> get(path: String): T = send("GET", path)
    private suspend inline fun <reified T> post(path: String, body: JsonObjectBuilder.() -> Unit = {}): T =
        send("POST", path, buildJsonObject(body))

    private suspend inline fun <reified T> patch(path: String, body: JsonObjectBuilder.() -> Unit): T =
        send("PATCH", path, buildJsonObject(body))

    private suspend fun delete(path: String) { send<JsonObject>("DELETE", path) }

    private suspend inline fun <reified T> send(method: String, path: String, body: JsonObject? = null): T = decode(fetch(method, path, body))

    /** The copy on the phone at once, when there is one, then the server's answer. */
    private inline fun <reified T> keep(path: String): Flow<Kept<T>> = flow {
        withContext(Dispatchers.IO) { cache?.read(path) }?.let { (at, json) ->
            val old = try {
                decode<T>(json)
            } catch (_: ApiError) {
                null
            }
            if (old != null) emit(Kept(old, at, false))
        }
        val json = fetch("GET", path, null)
        val now = System.currentTimeMillis()
        emit(Kept(decode<T>(json), now, true))
        withContext(Dispatchers.IO) { cache?.write(path, json, now) }
    }

    private inline fun <reified T> decode(text: String): T = try {
        LoftJson.decodeFromString<T>(text)
    } catch (_: SerializationException) {
        throw ApiError(-1, "That server answered with something this app can't read.")
    }

    private fun request(method: String, path: String, body: JsonObject?): Request {
        val url = "$base/api/v1$path".toHttpUrlOrNull() ?: throw ApiError(0, "That isn't a server address.")
        val payload = body?.toString()?.toRequestBody(JSON_TYPE)
        return Request.Builder().url(url).method(method, payload)
            .apply { if (token != null) header("Authorization", "Bearer $token") }
            .build()
    }

    private suspend fun fetch(method: String, path: String, body: JsonObject?): String = withContext(Dispatchers.IO) {
        val call = plain.newCall(request(method, path, body))
        val answer: Result<Pair<Int, String>> = suspendCancellableCoroutine { waiting ->
            waiting.invokeOnCancellation { call.cancel() }
            waiting.resume(runCatching { call.execute().use { it.code to (it.body?.string() ?: "") } })
        }
        val (code, text) = answer.getOrElse { throw ApiError(0, UNREACHABLE) }
        if (code !in 200..299) throw ApiError(code, problem(code, text))
        text
    }

    companion object {
        private val JSON_TYPE = "application/json".toMediaType()

        /** A stock seen for the first time is fetched from its source while we wait. */
        private val plain = OkHttpClient.Builder()
            .connectTimeout(6, TimeUnit.SECONDS).readTimeout(45, TimeUnit.SECONDS).callTimeout(55, TimeUnit.SECONDS)
            .build()

        /** The server sends a line every 25 s; silence for much longer means the connection is gone. */
        private val stream = plain.newBuilder().readTimeout(60, TimeUnit.SECONDS).callTimeout(0, TimeUnit.SECONDS).build()

        private fun enc(text: String): String = URLEncoder.encode(text, "UTF-8").replace("+", "%20")
        private fun plain(n: Double): String = n.toBigDecimal().stripTrailingZeros().toPlainString()

        fun event(json: String): LoftEvent? = try {
            LoftJson.decodeFromString<LoftEvent>(json.trim())
        } catch (_: SerializationException) {
            null
        }

        fun problem(code: Int, body: String): String {
            val detail = runCatching { LoftJson.decodeFromString<Problem>(body).detail as? JsonPrimitive }.getOrNull()?.contentOrNull
            return detail ?: "The server answered $code."
        }
    }
}
