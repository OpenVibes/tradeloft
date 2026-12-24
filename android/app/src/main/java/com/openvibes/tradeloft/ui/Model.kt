package com.openvibes.tradeloft.ui

import android.app.Application
import android.os.Build
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import com.openvibes.tradeloft.TradeloftApp
import com.openvibes.tradeloft.data.Api
import com.openvibes.tradeloft.data.ApiError
import com.openvibes.tradeloft.data.LoftEvent
import com.openvibes.tradeloft.data.Quote
import com.openvibes.tradeloft.data.StockRef
import com.openvibes.tradeloft.data.latest
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.launch
import java.io.IOException

enum class Tab(val title: String) { Today("Today"), Watchlist("Watchlist"), Portfolio("Portfolio"), Picks("Picks"), You("You") }

/** A page opened on top of a tab. */
sealed interface Place {
    data class Stock(val id: String) : Place
    data class Plan(val id: String) : Place
    data class Compare(val ids: List<String>) : Place
    data class Saved(val id: Int) : Place
    data object Alerts : Place
    data object Search : Place
    data object Record : Place
    data object Screener : Place
    data class Read(val ref: String) : Place
    data class OldVersion(val ref: String, val version: Int) : Place
    data class Write(val ref: String?) : Place
    data class Folder(val ref: String) : Place
    data class Ask(val stocks: List<StockRef> = emptyList(), val prompt: String = "") : Place
    data object Tasks : Place
    data class Task(val id: Int) : Place
    data object Watches : Place
    data object Market : Place
    data object Research : Place
    data object Settings : Place
}

class Question(val title: String, val text: String, val yes: String) {
    val answer = CompletableDeferred<Boolean>()
}

/** A line at the bottom of the screen, with a way back when there is one. */
class Message(val text: String, val action: String? = null, val onAction: () -> Unit = {})

/** What the screens share: who is signed in, where the person is, live prices, and doing things. */
class Model(application: Application) : AndroidViewModel(application) {
    val app = application as TradeloftApp
    private val scope = app.appScope

    var signedIn by mutableStateOf(app.api() != null)
        private set
    private var client: Api? = app.api()
    val api: Api get() = client ?: Api(app.store.server, null)

    var tab by mutableStateOf(Tab.Today)
        private set
    val places = mutableStateListOf<Place>()
    var lens by mutableStateOf("swing")
    var researchPart by mutableStateOf("pages")

    /** The colours and the look, kept on this phone. */
    var theme by mutableStateOf(app.store.theme)
        private set
    var simple by mutableStateOf(app.store.simple)
        private set

    fun wear(theme: String) {
        this.theme = theme
        app.store.theme = theme
    }

    fun simplify(on: Boolean) {
        simple = on
        app.store.simple = on
    }

    var unread by mutableIntStateOf(0)
        private set

    val events = MutableSharedFlow<LoftEvent>(extraBufferCapacity = 64, onBufferOverflow = BufferOverflow.DROP_OLDEST)
    val messages = Channel<Message>(Channel.BUFFERED)
    var question by mutableStateOf<Question?>(null)
        private set

    fun say(text: String?) {
        if (!text.isNullOrBlank()) messages.trySend(Message(text))
    }

    // ---- where the person is

    fun show(next: Tab) {
        places.clear()
        tab = next
    }

    fun open(place: Place) {
        if (places.lastOrNull() != place) places.add(place)
    }

    fun back() {
        places.removeLastOrNull()
    }

    /** Takes this page away when its work is done, even when another was opened over it meanwhile. */
    fun close(place: Place) {
        places.remove(place)
    }

    /** Opens a screen by the name it has in notifications, links and the test hooks. */
    fun go(where: String) {
        if (!signedIn) return
        val head = where.substringBefore(':')
        val rest = where.substringAfter(':', "")
        fun under(under: Tab, vararg on: Place) {
            show(under)
            on.forEach(::open)
        }
        when (head) {
            "today" -> show(Tab.Today)
            "alerts" -> under(Tab.Today, Place.Alerts)
            "watchlist" -> show(Tab.Watchlist)
            "portfolio" -> show(Tab.Portfolio)
            "stock" -> under(Tab.Watchlist, Place.Stock(rest))
            "plan" -> {
                under(Tab.Watchlist, Place.Stock(rest))
                open(Place.Plan(rest))
            }
            "compare" -> under(Tab.Watchlist, Place.Compare(rest.split(',').filter { it.isNotBlank() }))
            "picks" -> {
                lens = if (rest == "year") "year" else "swing"
                show(Tab.Picks)
            }
            "screener" -> under(Tab.Picks, Place.Screener)
            "record" -> under(Tab.Picks, Place.Record)
            "research", "decisions" -> {
                researchPart = if (head == "decisions") "decisions" else "pages"
                under(Tab.You, Place.Research)
            }
            "page" -> first(rest, { api.pages().latest().pages.firstOrNull()?.slug }) { under(Tab.You, Place.Research, Place.Read(it)) }
            "collection" -> first(rest, { api.collections().firstOrNull()?.slug }) { under(Tab.You, Place.Research, Place.Folder(it)) }
            "comparison" -> first(rest, { api.comparisons().firstOrNull()?.id?.toString() }) { ref ->
                ref.toIntOrNull()?.let { under(Tab.You, Place.Research, Place.Saved(it)) }
            }
            "you" -> show(Tab.You)
            "ask" -> under(Tab.You, Place.Ask())
            "tasks" -> under(Tab.You, Place.Tasks)
            "task" -> rest.toIntOrNull()?.let { under(Tab.You, Place.Task(it)) }
            "watches" -> under(Tab.You, Place.Watches)
            "market" -> under(Tab.You, Place.Market)
            "settings" -> under(Tab.You, Place.Settings)
        }
    }

    private fun first(ref: String, find: suspend () -> String?, then: (String) -> Unit) {
        if (ref != "first" && ref.isNotBlank()) return then(ref)
        scope.launch { quietly { find()?.let(then) } }
    }

    // ---- account

    /** Throws ApiError with a sentence for the person. */
    suspend fun signIn(server: String, email: String, password: String) {
        val anonymous = Api(server, null)
        val session = anonymous.login(email.trim(), password, "${Build.MANUFACTURER} ${Build.MODEL}")
        app.feed.reset()
        app.cache.clear()
        app.store.saveSession(server, session)
        client = app.api()
        reset()
        signedIn = true
        app.startWatching()
        // The first read of the alerts only notes where the server stands.
        scope.launch { quietly { app.feed.run() } }
    }

    fun signOut(reason: String? = null) {
        if (!signedIn) return
        val old = client
        signedIn = false
        client = null
        say(reason)
        scope.launch {
            app.forget()
            reset()
            if (reason == null) quietly { old?.logout() }
        }
    }

    private fun reset() {
        quotes.clear()
        unread = 0
        places.clear()
        tab = Tab.Today
        lens = "swing"
        researchPart = "pages"
    }

    /** True when the error was the session ending, which leads back to the sign-in page. */
    fun ended(e: IOException): Boolean {
        if (e is ApiError && e.signedOut) {
            signOut("Sign in again. This phone's session has ended.")
            return true
        }
        return false
    }

    private suspend fun quietly(block: suspend () -> Unit) {
        try {
            block()
        } catch (e: IOException) {
            ended(e)
        }
    }

    // ---- live prices

    val quotes = mutableStateMapOf<String, Quote>()

    /** The stocks on screen, by the part of the screen that shows them. */
    val watching = mutableMapOf<Any, kotlin.collections.Collection<String>>()
    private val wanted = mutableSetOf<String>()
    private val nudge = Channel<Unit>(Channel.CONFLATED)
    private var streaming = false
    private var leftAt = 0L

    private suspend fun readQuotes(ids: Set<String>) {
        if (ids.isEmpty()) return
        quietly { api.quotes(ids.take(150)).forEach { (id, quote) -> if (quote != null) quotes[id] = quote } }
    }

    suspend fun refreshUnread() {
        if (signedIn) quietly { unread = api.alerts(limit = 1).unread }
    }

    /** Runs while the app is on screen: the event stream, and a look every 20 seconds when it is down. */
    suspend fun watch() = coroutineScope {
        if (leftAt > 0 && System.currentTimeMillis() - leftAt > 60_000) events.tryEmit(LoftEvent(BACK))
        launch {
            while (true) {
                try {
                    api.events(onOpen = { streaming = true }, onEvent = { incoming.trySend(it) })
                } catch (e: IOException) {
                    if (ended(e)) return@launch
                } finally {
                    streaming = false
                }
                delay(5_000)
            }
        }
        launch {
            while (true) {
                delay(20_000)
                if (streaming) continue
                readQuotes(watching.values.flatten().toSet())
                refreshUnread()
                listOf("task", "alert").forEach { events.tryEmit(LoftEvent(it)) }
            }
        }
        launch {
            for (tick in nudge) {
                val now = wanted.toSet()
                wanted.clear()
                readQuotes(now)
                delay(1_500)
            }
        }
        launch { refreshUnread() }
        try {
            for (event in incoming) {
                when (event.kind) {
                    "prices" -> {
                        val seen = watching.values.flatten().toSet()
                        if (wanted.addAll(event.ids.filter { it in seen })) nudge.trySend(Unit)
                    }
                    "alert", "read" -> launch { refreshUnread() }
                }
                events.tryEmit(event)
            }
        } finally {
            leftAt = System.currentTimeMillis()
        }
    }

    private val incoming = Channel<LoftEvent>(Channel.UNLIMITED)

    // ---- doing things

    /** After a change made here: every screen that loaded something reads it again. */
    private fun changed() {
        events.tryEmit(LoftEvent(MINE))
    }

    /** Something the person asked for. It finishes even when they leave the screen; a refusal goes to [failed], or to the bottom line. */
    fun act(done: String? = null, failed: (String?) -> Unit = ::say, then: () -> Unit = {}, block: suspend (Api) -> Unit) {
        scope.launch {
            try {
                block(api)
                then()
                say(done)
                changed()
            } catch (e: IOException) {
                if (!ended(e)) failed(e.message)
            }
        }
    }

    /** The same, with a way back: the server keeps what was done and can take it back. */
    fun actWithUndo(done: String, block: suspend (Api) -> Unit) {
        scope.launch {
            try {
                block(api)
                changed()
                val step = api.activity().firstOrNull()?.takeIf { it.canUndo && !it.undone }
                messages.send(
                    if (step == null) Message(done)
                    else Message(done, "Undo") { act("Undone") { it.undo(step.id) } },
                )
            } catch (e: IOException) {
                if (!ended(e)) say(e.message)
            }
        }
    }

    fun readAlert(n: Int) {
        app.notifier.clear(n)
        scope.launch {
            quietly {
                api.readAlerts(listOf(n))
                refreshUnread()
            }
        }
    }

    suspend fun sure(title: String, text: String, yes: String): Boolean {
        question?.answer?.complete(false)
        val next = Question(title, text, yes)
        question = next
        return next.answer.await().also { if (question === next) question = null }
    }

    /** Asks first, then does it. */
    fun askThen(title: String, text: String, yes: String, then: () -> Unit) {
        scope.launch { if (sure(title, text, yes)) then() }
    }

    companion object {
        private const val MINE = "mine"
        private const val BACK = "back"

        /** Events every screen answers to, whatever it shows. */
        val ALWAYS = setOf(MINE, BACK)
    }
}
