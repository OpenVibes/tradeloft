package com.openvibes.tradeloft.service

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.openvibes.tradeloft.R
import com.openvibes.tradeloft.TradeloftApp
import com.openvibes.tradeloft.data.ApiError
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.IOException

/** "Live": asks for alerts every 15 seconds, so one that rings does so at once. */
class LiveService : Service() {
    private var job: Job? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val app = applicationContext as TradeloftApp
        val notification = NotificationCompat.Builder(this, Notifier.LIVE)
            .setSmallIcon(R.drawable.ic_stat_duck)
            .setContentTitle("Live alerts are on")
            .setContentText("Tradeloft looks every 15 seconds")
            .setContentIntent(app.notifier.open("settings", 0))
            .setOngoing(true)
            .setSilent(true)
            .setShowWhen(false)
            .build()
        try {
            // Must be called even when about to stop: the system was promised a foreground service.
            startForeground(NOTIFICATION, notification, if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0)
        } catch (_: Exception) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (app.api() == null || !app.store.live) {
            stopSelf()
            return START_NOT_STICKY
        }
        job?.cancel()
        job = app.appScope.launch {
            while (isActive && app.store.live && app.api() != null) {
                try {
                    app.feed.run()
                } catch (e: ApiError) {
                    if (e.signedOut) break // The next open of the app asks to sign in.
                } catch (_: IOException) {
                    // Out of reach for now.
                }
                delay(EVERY_MS)
            }
            stopSelf()
        }
        return START_STICKY
    }

    override fun onDestroy() {
        job?.cancel()
        super.onDestroy()
    }

    companion object {
        private const val EVERY_MS = 15_000L
        private const val NOTIFICATION = 1

        fun sync(context: Context, on: Boolean) {
            val intent = Intent(context, LiveService::class.java)
            if (!on) {
                context.stopService(intent)
                return
            }
            try {
                ContextCompat.startForegroundService(context, intent)
            } catch (_: Exception) {
                // Not allowed from the background; the next open of the app starts it.
            }
        }
    }
}
