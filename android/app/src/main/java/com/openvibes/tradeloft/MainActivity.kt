package com.openvibes.tradeloft

import android.Manifest
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.graphics.toArgb
import androidx.lifecycle.lifecycleScope
import com.openvibes.tradeloft.data.tidyAddress
import com.openvibes.tradeloft.service.FeedWorker
import com.openvibes.tradeloft.ui.Loft
import com.openvibes.tradeloft.ui.LoftTheme
import com.openvibes.tradeloft.ui.Model
import com.openvibes.tradeloft.ui.Root
import com.openvibes.tradeloft.ui.Skin
import com.openvibes.tradeloft.ui.skinOf
import com.openvibes.tradeloft.ui.skins
import kotlinx.coroutines.launch
import java.io.IOException

class MainActivity : ComponentActivity() {
    private val model: Model by viewModels()
    private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        dress(skinOf(model.theme, resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES))
        setContent {
            LaunchedEffect(model.signedIn) { if (model.signedIn) askForNotifications() }
            LoftTheme(model.theme, model.simple) {
                val skin = Loft.skin
                LaunchedEffect(skin) { dress(skin) }
                Root(model)
            }
        }
        if (savedInstanceState == null) handle(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handle(intent)
    }

    /** The bars, what is behind the page, and the picture the app starts with next time. */
    private fun dress(skin: Skin) {
        val bars = if (skin.light) SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT) else SystemBarStyle.dark(Color.TRANSPARENT)
        enableEdgeToEdge(bars, bars)
        window.setBackgroundDrawable(ColorDrawable(skin.floor.toArgb()))
        if (Build.VERSION.SDK_INT >= 31) {
            splashScreen.setSplashScreenTheme(
                when (skin) {
                    skins["white"] -> R.style.Theme_Tradeloft_White
                    skins["black"] -> R.style.Theme_Tradeloft_Black
                    else -> R.style.Theme_Tradeloft
                },
            )
        }
    }

    /** Asked once, right after signing in; afterwards the settings offer it. */
    private fun askForNotifications() {
        val store = model.app.store
        if (Build.VERSION.SDK_INT < 33 || store.askedNotifications || model.app.notifier.allowed()) return
        store.askedNotifications = true
        notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
    }

    private fun handle(intent: Intent) {
        val where = intent.getStringExtra(EXTRA_OPEN)
        intent.getIntExtra(EXTRA_ALERT, 0).takeIf { it > 0 && where != null }?.let(model::readAlert)
        if (!BuildConfig.DEBUG) {
            where?.let(model::go)
            return
        }
        // `adb shell am start -n com.openvibes.tradeloft/.MainActivity --es test_server … --es test_open …`
        val server = intent.getStringExtra("test_server")?.let(::tidyAddress)
        val email = intent.getStringExtra("test_email")
        val password = intent.getStringExtra("test_password")
        lifecycleScope.launch {
            if (server != null && email != null && password != null && !model.signedIn) {
                try {
                    model.signIn(server, email, password)
                } catch (e: IOException) {
                    model.say(e.message)
                }
            }
            intent.getStringExtra("test_theme")?.let(model::wear)
            intent.getStringExtra("test_simple")?.let { model.simplify(it == "1") }
            (intent.getStringExtra("test_open") ?: where)?.let(model::go)
            if (intent.getStringExtra("test_feed") == "1") FeedWorker.once(applicationContext)
        }
    }

    companion object {
        const val EXTRA_OPEN = "open"
        const val EXTRA_ALERT = "alert"
    }
}
