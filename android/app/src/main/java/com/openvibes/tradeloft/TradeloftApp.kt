package com.openvibes.tradeloft

import android.app.Application
import com.openvibes.tradeloft.data.Api
import com.openvibes.tradeloft.data.Cache
import com.openvibes.tradeloft.data.Store
import com.openvibes.tradeloft.service.FeedSync
import com.openvibes.tradeloft.service.FeedWorker
import com.openvibes.tradeloft.service.LiveService
import com.openvibes.tradeloft.service.Notifier
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import java.io.File

class TradeloftApp : Application() {
    /** Work that must finish even when the screen that asked for it is gone. */
    val appScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    lateinit var store: Store
        private set
    lateinit var cache: Cache
        private set
    lateinit var notifier: Notifier
        private set
    lateinit var feed: FeedSync
        private set

    override fun onCreate() {
        super.onCreate()
        store = Store(this)
        cache = Cache(File(filesDir, "kept"))
        notifier = Notifier(this).apply { createChannels() }
        feed = FeedSync(this, ::api, notifier)
        if (api() != null) startWatching()
    }

    fun api(): Api? = store.api(cache)

    fun startWatching() {
        FeedWorker.schedule(this)
        LiveService.sync(this, store.live)
    }

    /** Signing out: nothing keeps watching, nothing stays in the shade or on the disk. */
    suspend fun forget() {
        store.clearSession()
        FeedWorker.cancel(this)
        LiveService.sync(this, false)
        feed.reset()
        notifier.cancelAll()
        cache.clear()
    }
}
