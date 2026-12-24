package com.openvibes.tradeloft.service

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.openvibes.tradeloft.MainActivity
import com.openvibes.tradeloft.R
import com.openvibes.tradeloft.data.Alert
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus

class Notifier(private val context: Context) {
    private val manager = NotificationManagerCompat.from(context)
    private val system = context.getSystemService(NotificationManager::class.java)

    fun createChannels() {
        fun channel(id: String, name: String, importance: Int, about: String, badge: Boolean = true) =
            system.createNotificationChannel(
                NotificationChannel(id, name, importance).apply {
                    description = about
                    setShowBadge(badge)
                },
            )
        channel(NOW, "Ring now", NotificationManager.IMPORTANCE_HIGH, "What you asked to be rung for: a trend that turns, a price that is reached")
        channel(TODAY, "Today", NotificationManager.IMPORTANCE_LOW, "Worth a look today, without a sound")
        channel(NOTES, "Daily notes", NotificationManager.IMPORTANCE_LOW, "The morning and evening note")
        channel(LIVE, "Live alerts", NotificationManager.IMPORTANCE_MIN, "Shown while the phone looks every 15 seconds", badge = false)
    }

    fun allowed(): Boolean = Build.VERSION.SDK_INT < 33 ||
        ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    /** Oldest first, so the newest ends on top. */
    fun show(alerts: List<Alert>) {
        alerts.forEach(::show)
        val shown = system.activeNotifications.count { it.tag == ALERT_TAG }
        if (alerts.isEmpty() || shown < 3) return
        val summary = base(TODAY, "alerts", 0)
            .setContentTitle(Words.plural(shown, "alert"))
            .setGroupSummary(true)
            .setGroupAlertBehavior(NotificationCompat.GROUP_ALERT_CHILDREN)
            .build()
        post(SUMMARY_TAG, 0, summary)
    }

    private fun show(alert: Alert) {
        val channel = when {
            alert.level == "now" -> NOW
            alert.kind == "note" -> NOTES
            else -> TODAY
        }
        val body = realMinus(alert.body)
        val builder = base(channel, Links.place(alert), alert.n)
            .setContentTitle(realMinus(alert.title))
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setPriority(if (channel == NOW) NotificationCompat.PRIORITY_HIGH else NotificationCompat.PRIORITY_LOW)
        Times.instant(alert.at)?.let { builder.setWhen(it.toEpochMilli()).setShowWhen(true) }
        post(ALERT_TAG, alert.n, builder.build())
    }

    private fun base(channel: String, place: String, request: Int) = NotificationCompat.Builder(context, channel)
        .setSmallIcon(R.drawable.ic_stat_duck)
        .setColor(DUCK_YELLOW)
        .setContentIntent(open(place, request))
        .setAutoCancel(true)
        .setOnlyAlertOnce(true)
        .setGroup(ALERT_TAG)

    fun clear(n: Int) = manager.cancel(ALERT_TAG, n)

    /** Everything was read here or on another screen. */
    fun clearAlerts() {
        system.activeNotifications.filter { it.tag == ALERT_TAG || it.tag == SUMMARY_TAG }.forEach { manager.cancel(it.tag, it.id) }
    }

    fun cancelAll() = manager.cancelAll()

    fun open(where: String, request: Int): PendingIntent = PendingIntent.getActivity(
        context, request,
        Intent(context, MainActivity::class.java)
            .setAction("com.openvibes.tradeloft.open.$where")
            .putExtra(MainActivity.EXTRA_OPEN, where)
            .putExtra(MainActivity.EXTRA_ALERT, request)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    private fun post(tag: String, id: Int, notification: Notification) {
        if (!allowed()) return
        try {
            manager.notify(tag, id, notification)
        } catch (_: SecurityException) {
            // The permission was taken back between the check and now.
        }
    }

    companion object {
        const val NOW = "now"
        const val TODAY = "today"
        const val NOTES = "notes"
        const val LIVE = "live"
        private const val ALERT_TAG = "alert"
        private const val SUMMARY_TAG = "alerts"
        private const val DUCK_YELLOW = 0xFFFFD84D.toInt()
    }
}
