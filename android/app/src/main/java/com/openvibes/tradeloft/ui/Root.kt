package com.openvibes.tradeloft.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.flow.receiveAsFlow

@Composable
fun Root(model: Model) {
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(Unit) {
        model.messages.receiveAsFlow().collect {
            val answer = snackbar.showSnackbar(it.text, it.action, duration = if (it.action != null) SnackbarDuration.Long else SnackbarDuration.Short)
            if (answer == SnackbarResult.ActionPerformed) it.onAction()
        }
    }
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(model.signedIn, owner) {
        if (model.signedIn) owner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) { model.watch() }
    }
    BackHandler(enabled = model.signedIn && model.places.isEmpty() && model.tab != Tab.Today) { model.show(Tab.Today) }
    BackHandler(enabled = model.places.isNotEmpty()) { model.back() }

    val tabs = model.signedIn && model.places.isEmpty()
    Scaffold(
        containerColor = Loft.floor,
        contentColor = Loft.chalk,
        contentWindowInsets = WindowInsets(0),
        snackbarHost = {
            SnackbarHost(snackbar, if (tabs) Modifier else Modifier.navigationBarsPadding().imePadding()) {
                Snackbar(it, containerColor = Loft.chalk, contentColor = Loft.floor, actionColor = Loft.floor, shape = Rounded)
            }
        },
        bottomBar = { if (tabs) Tabs(model) },
    ) { padding ->
        Box(
            Modifier.fillMaxSize().padding(padding).consumeWindowInsets(padding).statusBarsPadding()
                .windowInsetsPadding(WindowInsets.displayCutout.only(WindowInsetsSides.Horizontal))
                .then(if (tabs) Modifier else Modifier.navigationBarsPadding()).imePadding(),
        ) { if (model.signedIn) Screens(model) else SignIn(model) }
    }
    model.question?.let { q ->
        AlertDialog(
            onDismissRequest = { q.answer.complete(false) },
            containerColor = Loft.sheet,
            shape = Rounded,
            title = { Text(q.title, style = Type.heading) },
            text = { Text(q.text, style = Type.body, color = Loft.quiet) },
            confirmButton = { Btn(q.yes, { q.answer.complete(true) }, look = Look.Danger) },
            dismissButton = { Btn("Cancel", { q.answer.complete(false) }) },
        )
    }
}

@Composable
private fun Screens(model: Model) {
    val kept = rememberSaveableStateHolder()
    val here: Any = model.places.lastOrNull() ?: model.tab
    AnimatedContent(here, transitionSpec = { if (Loft.simple) EnterTransition.None togetherWith ExitTransition.None else fadeIn(tween(160)) togetherWith fadeOut(tween(90)) }, label = "screen") { screen ->
        kept.SaveableStateProvider(screen.toString()) {
            Box(Modifier.fillMaxSize()) {
                when (screen) {
                    Tab.Today -> TodayScreen(model)
                    Tab.Watchlist -> WatchlistScreen(model)
                    Tab.Picks -> PicksScreen(model)
                    Tab.Portfolio -> PortfolioScreen(model)
                    Tab.You -> YouScreen(model)
                    is Place.Stock -> StockScreen(model, screen.id)
                    is Place.Plan -> PlanScreen(model, screen.id)
                    is Place.Compare -> CompareScreen(model, screen.ids)
                    is Place.Saved -> SavedComparison(model, screen.id)
                    Place.Alerts -> AlertsScreen(model)
                    Place.Search -> SearchScreen(model)
                    Place.Record -> RecordScreen(model)
                    Place.Screener -> ScreenerScreen(model)
                    is Place.Read -> PageScreen(model, screen.ref)
                    is Place.OldVersion -> OldVersionScreen(model, screen.ref, screen.version)
                    is Place.Write -> WriteScreen(model, screen.ref)
                    is Place.Folder -> CollectionScreen(model, screen.ref)
                    is Place.Ask -> AskScreen(model, screen)
                    Place.Tasks -> TasksScreen(model)
                    is Place.Task -> TaskScreen(model, screen.id)
                    Place.Watches -> WatchesScreen(model)
                    Place.Market -> MarketScreen(model)
                    Place.Research -> ResearchScreen(model)
                    Place.Settings -> SettingsScreen(model)
                }
            }
        }
    }
}

@Composable
private fun Tabs(model: Model) {
    Column(Modifier.fillMaxWidth().background(Loft.deep)) {
        Line()
        Row(Modifier.fillMaxWidth().navigationBarsPadding()) {
            Tab.entries.forEach { tab ->
                val on = model.tab == tab
                val icon = when (tab) {
                    Tab.Today -> Icons.Today
                    Tab.Watchlist -> Icons.Grid
                    Tab.Picks -> Icons.Star
                    Tab.Portfolio -> Icons.Case
                    Tab.You -> Icons.Person
                }
                val ink = if (on) Loft.chalk else Loft.quiet
                Column(
                    Modifier.weight(1f).selectable(selected = on, role = Role.Tab) { model.show(tab) }.defaultMinSize(minHeight = 60.dp).padding(vertical = 7.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    Icon(icon, null, Modifier.size(23.dp), tint = ink)
                    Text(tab.title, style = Type.tiny, fontWeight = if (on) FontWeight.W600 else FontWeight.W400, color = ink, maxLines = 1, softWrap = false)
                }
            }
        }
    }
}
