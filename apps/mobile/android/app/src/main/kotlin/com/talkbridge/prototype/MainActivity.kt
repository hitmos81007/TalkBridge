package com.talkbridge.prototype

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Person
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    companion object {
        private const val SHARE_CHANNEL = "com.talkbridge/share"
        private const val NOTIF_CHANNEL = "com.talkbridge/notifications"
        private const val INCOMING_CALL_CHANNEL_ID = "talkbridge_incoming_calls"
        private const val INCOMING_CALL_NOTIF_ID = 41001

        const val ACTION_OPEN_CALL = "com.talkbridge.prototype.ACTION_OPEN_CALL"
        const val ACTION_ANSWER_CALL = "com.talkbridge.prototype.ACTION_ANSWER_CALL"
        const val ACTION_DECLINE_CALL = "com.talkbridge.prototype.ACTION_DECLINE_CALL"

        private const val REQ_CODE_OPEN = 1001
        private const val REQ_CODE_ANSWER = 1002
        private const val REQ_CODE_DECLINE = 1003

        private const val EXTRA_CALL_ID = "call_id"
        private const val EXTRA_CALL_TYPE = "call_type"
        private const val EXTRA_INVITATION_ID = "invitation_id"
        private const val EXTRA_NOTIF_ACTION = "notif_action"
    }

    private var notifChannel: MethodChannel? = null
    private var pendingCallAction: Map<String, String>? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        extractActionFromIntent(intent)?.let { actionMap ->
            pendingCallAction = actionMap
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        extractActionFromIntent(intent)?.let { actionMap ->
            cancelIncomingNotification()
            if (notifChannel != null) {
                notifChannel?.invokeMethod("onCallNotificationAction", actionMap)
            } else {
                pendingCallAction = actionMap
            }
        }
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, SHARE_CHANNEL)
            .setMethodCallHandler { call, result ->
                if (call.method == "shareText") {
                    val text = call.argument<String>("text") ?: ""
                    val subject = call.argument<String>("subject") ?: "TalkBridge Location"
                    val sendIntent = Intent(Intent.ACTION_SEND).apply {
                        action = Intent.ACTION_SEND
                        putExtra(Intent.EXTRA_TEXT, text)
                        putExtra(Intent.EXTRA_SUBJECT, subject)
                        type = "text/plain"
                    }
                    val chooser = Intent.createChooser(sendIntent, subject)
                    startActivity(chooser)
                    result.success(true)
                } else {
                    result.notImplemented()
                }
            }

        val channel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, NOTIF_CHANNEL)
        notifChannel = channel
        channel.setMethodCallHandler { call, result ->
            when (call.method) {
                "showIncomingCallNotification" -> {
                    val callerName = call.argument<String>("callerName") ?: "TalkBridge Call"
                    val callId = call.argument<String>("callId") ?: ""
                    val callType = call.argument<String>("callType") ?: "regular_number"
                    val invitationId = call.argument<String>("invitationId") ?: ""
                    if (callId.isBlank()) {
                        result.error("INVALID_ARGS", "callId is required", null)
                        return@setMethodCallHandler
                    }
                    val shown = showIncomingCallStyleNotification(
                        callerName = callerName,
                        callId = callId,
                        callType = callType,
                        invitationId = invitationId,
                    )
                    result.success(shown)
                }
                "cancelIncomingCallNotification" -> {
                    cancelIncomingNotification()
                    result.success(true)
                }
                "consumePendingCallAction" -> {
                    val action = pendingCallAction
                    pendingCallAction = null
                    result.success(action)
                }
                else -> result.notImplemented()
            }
        }
    }

    private fun extractActionFromIntent(intent: Intent?): Map<String, String>? {
        if (intent == null) return null
        val callId = intent.getStringExtra(EXTRA_CALL_ID) ?: return null
        if (callId.isBlank()) return null

        val actionName = when (intent.action) {
            ACTION_ANSWER_CALL -> "answer"
            ACTION_DECLINE_CALL -> "decline"
            ACTION_OPEN_CALL -> "open"
            else -> intent.getStringExtra(EXTRA_NOTIF_ACTION) ?: return null
        }
        val callType = intent.getStringExtra(EXTRA_CALL_TYPE) ?: "regular_number"
        val invitationId = intent.getStringExtra(EXTRA_INVITATION_ID) ?: ""
        return mapOf(
            "action" to actionName,
            "callId" to callId,
            "callType" to callType,
            "invitationId" to invitationId,
        )
    }

    private fun buildActionPendingIntent(
        action: String,
        actionLabel: String,
        requestCode: Int,
        callId: String,
        callType: String,
        invitationId: String,
    ): PendingIntent {
        val intent = Intent(this, MainActivity::class.java).apply {
            this.action = action
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(EXTRA_CALL_ID, callId)
            putExtra(EXTRA_CALL_TYPE, callType)
            putExtra(EXTRA_INVITATION_ID, invitationId)
            putExtra(EXTRA_NOTIF_ACTION, actionLabel)
        }
        val piFlags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        return PendingIntent.getActivity(this, requestCode, intent, piFlags)
    }

    private fun cancelIncomingNotification() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        nm.cancel(INCOMING_CALL_NOTIF_ID)
    }

    private fun hasPostNotificationsPermission(): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            return true
        }
        return checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    }

    private fun showIncomingCallStyleNotification(
        callerName: String,
        callId: String,
        callType: String,
        invitationId: String,
    ): Boolean {
        if (!hasPostNotificationsPermission()) {
            // Fall back safely to in-app banner signalling when POST_NOTIFICATIONS is not granted.
            return false
        }

        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                INCOMING_CALL_CHANNEL_ID,
                "Incoming TalkBridge Calls",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "High-priority alerts for incoming translated calls"
                lockscreenVisibility = Notification.VISIBILITY_PRIVATE
            }
            nm.createNotificationChannel(channel)
        }

        val openPendingIntent = buildActionPendingIntent(
            action = ACTION_OPEN_CALL,
            actionLabel = "open",
            requestCode = REQ_CODE_OPEN,
            callId = callId,
            callType = callType,
            invitationId = invitationId,
        )
        val answerPendingIntent = buildActionPendingIntent(
            action = ACTION_ANSWER_CALL,
            actionLabel = "answer",
            requestCode = REQ_CODE_ANSWER,
            callId = callId,
            callType = callType,
            invitationId = invitationId,
        )
        val declinePendingIntent = buildActionPendingIntent(
            action = ACTION_DECLINE_CALL,
            actionLabel = "decline",
            requestCode = REQ_CODE_DECLINE,
            callId = callId,
            callType = callType,
            invitationId = invitationId,
        )

        // Lock-screen safe public notification (never exposes caller number or sensitive identifiers).
        val publicBuilder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, INCOMING_CALL_CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        val publicNotification = publicBuilder
            .setSmallIcon(android.R.drawable.sym_call_incoming)
            .setContentTitle("Incoming TalkBridge Call")
            .setContentText("Unlock to view caller details")
            .setCategory(Notification.CATEGORY_CALL)
            .build()

        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, INCOMING_CALL_CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }

        builder.setSmallIcon(android.R.drawable.sym_call_incoming)
            .setContentTitle(
                if (callType == "internet") "Incoming Internet Call" else "Incoming Regular Number Call"
            )
            .setContentText(callerName)
            .setCategory(Notification.CATEGORY_CALL)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setPublicVersion(publicNotification)
            .setContentIntent(openPendingIntent)
            .setOngoing(true)
            .setAutoCancel(true)
            .setFullScreenIntent(openPendingIntent, true)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val caller = Person.Builder().setName(callerName).setImportant(true).build()
            builder.setStyle(
                Notification.CallStyle.forIncomingCall(
                    caller,
                    declinePendingIntent,
                    answerPendingIntent,
                )
            )
        } else {
            @Suppress("DEPRECATION")
            builder.addAction(android.R.drawable.ic_menu_close_clear_cancel, "Decline", declinePendingIntent)
            @Suppress("DEPRECATION")
            builder.addAction(android.R.drawable.sym_action_call, "Answer", answerPendingIntent)
        }

        nm.notify(INCOMING_CALL_NOTIF_ID, builder.build())
        return true
    }
}
