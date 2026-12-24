package com.openvibes.tradeloft.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Api
import com.openvibes.tradeloft.data.tidyAddress
import kotlinx.coroutines.launch
import java.io.IOException

/** Signs in, or on a server nobody has used yet makes the owner's account first. */
@Composable
fun SignIn(model: Model) {
    var server by rememberSaveable { mutableStateOf(model.app.store.server) }
    var email by rememberSaveable { mutableStateOf(model.app.store.email) }
    var name by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var fresh by rememberSaveable { mutableStateOf(false) }
    var error by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val focus = LocalFocusManager.current

    fun go() {
        val address = tidyAddress(server)
        error = when {
            address == null -> "Type the server's address, for example http://100.64.0.1:8720."
            email.isBlank() || password.isEmpty() -> "Type your email and password."
            else -> ""
        }
        if (address == null || error.isNotEmpty() || busy) return
        busy = true
        focus.clearFocus()
        scope.launch {
            try {
                val anonymous = Api(address, null)
                val empty = anonymous.authState().needsOwner
                if (empty && !fresh) {
                    fresh = true
                } else {
                    if (empty) anonymous.register(email.trim(), password, name.trim())
                    model.signIn(address, email, password)
                }
            } catch (e: IOException) {
                error = e.message.orEmpty()
            } finally {
                busy = false
            }
        }
    }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 24.dp, vertical = 28.dp)) {
        Spacer(Modifier.height(16.dp))
        DuckMark(Modifier.size(width = 72.dp, height = 48.dp), Loft.duck)
        Text("Tradeloft", style = Type.title, modifier = Modifier.padding(top = 14.dp))
        Text(
            if (fresh) "Nobody has used this server yet. Make the first account: it owns the room." else "Get your ducks in a row.",
            style = Type.body, color = Loft.quiet, modifier = Modifier.padding(top = 2.dp, bottom = 26.dp),
        )
        Field(server, { server = it; fresh = false }, "Server address", hint = "http://100.64.0.1:8720", keyboard = KeyboardType.Uri)
        if (fresh) {
            Spacer(Modifier.height(14.dp))
            Field(name, { name = it }, "Your name", hint = "Shown beside what you write")
        }
        Spacer(Modifier.height(14.dp))
        Field(email, { email = it }, "Email", hint = "you@example.com", keyboard = KeyboardType.Email)
        Spacer(Modifier.height(14.dp))
        Field(password, { password = it }, if (fresh) "Choose a password" else "Password", password = true, onDone = ::go)
        if (error.isNotEmpty()) {
            Text(error, style = Type.body, color = Loft.down, modifier = Modifier.fillMaxWidth().padding(top = 12.dp).semantics { liveRegion = LiveRegionMode.Polite })
        }
        Spacer(Modifier.height(18.dp))
        Btn(
            if (busy) "One moment…" else if (fresh) "Make the account" else "Sign in",
            ::go, Modifier.fillMaxWidth(), Look.Main, enabled = !busy,
        )
        Hint("Your own server, over your own network. Plain HTTP is fine there: reach it through Tailscale or WireGuard.", Modifier.padding(top = 16.dp))
    }
}
