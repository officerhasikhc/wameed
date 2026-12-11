package com.wameed

import org.json.JSONObject
import java.util.concurrent.BlockingQueue
import java.util.concurrent.TimeUnit

/** نتيجة انتظار رسالة ready من الكمبيوتر بعد file_meta. */
sealed class ReadyOutcome {
    /** الكمبيوتر جاهز، ويُكمل الاستقبال من [offset]. */
    data class Ready(val offset: Long) : ReadyOutcome()

    /** الكمبيوتر رفض النقل قبل أن يبدأ (قرص ممتلئ، صلاحيات...). */
    data class Rejected(val message: String) : ReadyOutcome()

    /** انقطع الاتصال قبل ready. */
    object ConnectionLost : ReadyOutcome()

    /** لم تصل ready خلال المهلة: لا نخمّن موضع الاستئناف. */
    object TimedOut : ReadyOutcome()
}

/**
 * الهاتف لا يبث بايتًا واحدًا قبل أن يعرف من أين يستأنف الكمبيوتر.
 * كان ينتظر 750 ملّي ثانية ثم يبدأ من الصفر، والكمبيوتر يُلحق بملفه الجزئي:
 * ملف تالف بالحجم الصحيح يُعلَن سليمًا (حادثة 2026-12-03).
 */
object ReadyHandshake {

    const val READY_TIMEOUT_MS = 30_000L

    /**
     * علامة محلية (لا تعبر الشبكة) يضعها مستمع WebSocket في طابور الردود
     * حين ينقطع الاتصال، كي لا ينتظر أحد ردًا لن يأتي.
     */
    const val CONNECTION_LOST = "ws_failure"

    fun await(
        queue: BlockingQueue<JSONObject>,
        transferId: String,
        fileSize: Long,
        timeoutMs: Long = READY_TIMEOUT_MS,
    ): ReadyOutcome {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (true) {
            val remaining = deadline - System.currentTimeMillis()
            if (remaining <= 0) return ReadyOutcome.TimedOut
            val msg = queue.poll(remaining, TimeUnit.MILLISECONDS) ?: return ReadyOutcome.TimedOut
            if (!belongsTo(msg, transferId)) continue
            when (msg.optString("status")) {
                WameedProtocol.STATUS_READY ->
                    return ReadyOutcome.Ready(msg.optLong("offset", 0L).coerceIn(0L, fileSize))
                WameedProtocol.STATUS_ERROR ->
                    return ReadyOutcome.Rejected(msg.optString("message", ""))
                CONNECTION_LOST ->
                    return ReadyOutcome.ConnectionLost
            }
        }
    }

    /** إطار بلا transfer_id (كمبيوتر أقدم) يُنسب لهذا النقل؛ إطار لنقل آخر يُتجاهل. */
    private fun belongsTo(msg: JSONObject, transferId: String): Boolean {
        val id = msg.optString("transfer_id", "")
        return id.isEmpty() || id == transferId
    }
}
