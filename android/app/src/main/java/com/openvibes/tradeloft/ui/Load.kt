@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class, kotlinx.coroutines.ExperimentalCoroutinesApi::class)

package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Api
import com.openvibes.tradeloft.data.Kept
import com.openvibes.tradeloft.logic.Times
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.flow.flow
import java.io.IOException
import java.time.Instant

/** What a screen read for itself. The old value stays while it is read again, so nothing flashes. */
class Loaded<T>(val value: T?, val error: String?, private val at: Long, private val fresh: Boolean, val busy: Boolean, val reload: () -> Unit) {
    /** "14:32" when what is shown is the copy on the phone, otherwise null. */
    val copyFrom: String? get() = if (value == null || fresh) null else Times.at(Instant.ofEpochMilli(at))
}

/**
 * The first of [keys] is what this is about: when it changes, what was shown goes away. When only the others change, the old
 * answer stays until the new one is there. Also reads again when the server says one of [on] changed, after the person's own changes, and on request.
 */
@Composable
fun <T> loadKept(model: Model, vararg keys: Any?, on: Set<String> = emptySet(), block: (Api) -> Flow<Kept<T>>): Loaded<T> {
    val asked = keys.toList()
    val subject = asked.firstOrNull()
    var kept by remember(subject) { mutableStateOf<Kept<T>?>(null) }
    var keptFor by remember(subject) { mutableStateOf(asked) }
    var error by remember(*keys) { mutableStateOf<String?>(null) }
    var busy by remember(*keys) { mutableStateOf(true) }
    var round by remember { mutableIntStateOf(0) }
    LaunchedEffect(round, *keys) {
        busy = true
        try {
            block(model.api).collect { next ->
                if (next.fresh || kept == null || keptFor != asked) {
                    kept = next
                    keptFor = asked
                }
                if (next.fresh) error = null
            }
        } catch (e: IOException) {
            if (!model.ended(e)) {
                error = e.message
                kept = if (keptFor == asked) kept?.copy(fresh = false) else null
            }
        }
        busy = false
    }
    LaunchedEffect(model) {
        model.events.filter { it.kind in on || it.kind in Model.ALWAYS }.collectLatest {
            if (it.kind !in Model.ALWAYS) delay(1_000) // Events come in bursts; one read serves them all.
            round++
        }
    }
    return Loaded(kept?.value, error, kept?.at ?: 0, kept?.fresh ?: false, busy) { round++ }
}

@Composable
fun <T> load(model: Model, vararg keys: Any?, on: Set<String> = emptySet(), block: suspend (Api) -> T): Loaded<T> =
    loadKept(model, *keys, on = on) { api -> flow { emit(Kept(block(api), System.currentTimeMillis(), true)) } }

/** The quiet line over a copy kept on the phone, and why it isn't newer. */
@Composable
fun CopyLine(what: Loaded<*>, word: String = "Prices from", modifier: Modifier = Modifier) {
    val from = what.copyFrom
    if (from != null) Hint(listOfNotNull("$word $from.", what.error).joinToString(" "), modifier.fillMaxWidth().padding(vertical = 6.dp))
    else if (what.value != null && what.error != null) Hint(what.error, modifier.fillMaxWidth().padding(vertical = 6.dp))
}

/** Before there is anything to show: waiting, or what went wrong. */
@Composable
fun Waiting(what: Loaded<*>, modifier: Modifier = Modifier) {
    if (what.value != null) return
    if (what.error != null) Trouble(what.error, what.reload, modifier.padding(vertical = 8.dp)) else Loading(modifier)
}

@Composable
fun Pull(what: Loaded<*>, content: @Composable () -> Unit) {
    var pulled by remember { mutableStateOf(false) }
    LaunchedEffect(what.busy) { if (!what.busy) pulled = false }
    PullToRefreshBox(
        isRefreshing = pulled,
        onRefresh = {
            pulled = true
            what.reload()
        },
        modifier = Modifier.fillMaxSize(),
    ) { content() }
}
