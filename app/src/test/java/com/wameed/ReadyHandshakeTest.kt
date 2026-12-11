package com.wameed

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.concurrent.LinkedBlockingQueue

/**
 * انتظار رسالة ready بعد file_meta: الهاتف لا يبث بايتًا واحدًا قبل أن يعرف من أين
 * يستأنف الكمبيوتر (حادثة 2026-12-03: ready متأخرة = ملف تالف يُعلَن سليمًا).
 */
class ReadyHandshakeTest {

    private val chunk = WameedProtocol.TRANSFER_CHUNK_SIZE.toLong()
    private val fileSize = 10 * chunk
    private val transferId = "a2w-video"

    private fun ready(offset: Long, id: String = transferId) = JSONObject()
        .put("status", WameedProtocol.STATUS_READY)
        .put("transfer_id", id)
        .put("offset", offset)

    @Test
    fun `ready that arrives late is still honored`() {
        val queue = LinkedBlockingQueue<JSONObject>()
        Thread {
            Thread.sleep(1_500)
            queue.put(ready(3 * chunk))
        }.start()

        val outcome = ReadyHandshake.await(queue, transferId, fileSize)

        assertEquals(ReadyOutcome.Ready(3 * chunk), outcome)
    }

    @Test
    fun `ready that belongs to another transfer is ignored`() {
        val queue = LinkedBlockingQueue(listOf(ready(7 * chunk, id = "a2w-other-file"), ready(0L)))

        val outcome = ReadyHandshake.await(queue, transferId, fileSize)

        assertEquals(ReadyOutcome.Ready(0L), outcome)
    }

    @Test
    fun `pc error before ready rejects the transfer with the pc message`() {
        val error = JSONObject()
            .put("status", WameedProtocol.STATUS_ERROR)
            .put("transfer_id", transferId)
            .put("message", "disk_full")

        val outcome = ReadyHandshake.await(LinkedBlockingQueue(listOf(error)), transferId, fileSize)

        assertEquals(ReadyOutcome.Rejected("disk_full"), outcome)
    }

    @Test
    fun `connection lost before ready ends the wait at once`() {
        val lost = JSONObject().put("status", ReadyHandshake.CONNECTION_LOST)
        val started = System.currentTimeMillis()

        val outcome = ReadyHandshake.await(LinkedBlockingQueue(listOf(lost)), transferId, fileSize)

        assertEquals(ReadyOutcome.ConnectionLost, outcome)
        assertTrue(System.currentTimeMillis() - started < 1_000)
    }

    @Test
    fun `no ready within the timeout fails instead of guessing an offset`() {
        val outcome = ReadyHandshake.await(LinkedBlockingQueue(), transferId, fileSize, timeoutMs = 200)

        assertEquals(ReadyOutcome.TimedOut, outcome)
    }
}
