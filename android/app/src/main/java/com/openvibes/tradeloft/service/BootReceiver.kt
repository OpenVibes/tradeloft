package com.openvibes.tradeloft.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.openvibes.tradeloft.TradeloftApp

/** After a restart or an update the checks start again. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.applicationContext as TradeloftApp
        if (app.api() != null) app.startWatching()
    }
}
