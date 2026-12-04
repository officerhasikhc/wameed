import os
import sys
import tempfile
import unittest


SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


from transfer_utils import (  # noqa: E402
    SendBackpressure,
    TransferAckState,
    parse_dropped_paths,
    partial_path,
    prepare_resume,
)


CHUNK = 1024


class PartialResumeTests(unittest.TestCase):
    """الملف الجزئي الذي يُستأنف منه نقل وارد (حادثة 2026-12-03)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.save_dir = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def _leave_partial(self, transfer_id, nbytes):
        path = partial_path(self.save_dir, transfer_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"A" * nbytes)
        return path

    def test_partial_left_by_another_file_with_same_name_is_not_resumed(self):
        # video.mp4 بحجمين مختلفين = معرّفا نقل مختلفان من الهاتف
        self._leave_partial("a2w-first-video", 3 * CHUNK)

        offset = prepare_resume(partial_path(self.save_dir, "a2w-second-video"), 10 * CHUNK, CHUNK)

        self.assertEqual(offset, 0)

    def test_partial_cut_mid_chunk_resumes_from_last_whole_chunk(self):
        # انقطع النقل وسط كتابة القطعة الثالثة
        path = self._leave_partial("a2w-video", 2 * CHUNK + 300)

        offset = prepare_resume(path, 10 * CHUNK, CHUNK)

        self.assertEqual(offset, 2 * CHUNK)
        self.assertEqual(os.path.getsize(path), 2 * CHUNK)

    def test_partial_larger_than_the_file_is_discarded(self):
        path = self._leave_partial("a2w-video", 12 * CHUNK)

        offset = prepare_resume(path, 10 * CHUNK, CHUNK)

        self.assertEqual(offset, 0)
        self.assertFalse(os.path.exists(path))

    def test_transfer_id_from_the_wire_cannot_escape_the_partial_folder(self):
        partial_dir = os.path.realpath(os.path.dirname(partial_path(self.save_dir, "a2w-ok")))

        for hostile in ("../../Windows/evil", "..\\..\\evil", "C:\\evil", "a/b", ""):
            with self.subTest(transfer_id=hostile):
                path = os.path.realpath(partial_path(self.save_dir, hostile))
                self.assertEqual(os.path.dirname(path), partial_dir)

        self.assertNotEqual(
            partial_path(self.save_dir, "../x"),
            partial_path(self.save_dir, "../y"),
        )


class DroppedPathParsingTests(unittest.TestCase):
    def test_parses_braced_and_plain_windows_paths(self):
        data = r"{C:\Users\super\Videos\big movie.mp4} C:\Temp\clip.txt {D:\Arabic Files\ملف طويل.pdf}"

        paths = parse_dropped_paths(data)

        self.assertEqual(
            paths,
            [
                r"C:\Users\super\Videos\big movie.mp4",
                r"C:\Temp\clip.txt",
                r"D:\Arabic Files\ملف طويل.pdf",
            ],
        )

    def test_ignores_blank_drop_payload(self):
        self.assertEqual(parse_dropped_paths("   "), [])


class TransferAckStateTests(unittest.TestCase):
    def test_updates_received_bytes_monotonically_from_ack_messages(self):
        state = TransferAckState(total_bytes=1_000)

        state.apply_message({"status": "progress", "received_bytes": 400, "chunk_index": 2})
        state.apply_message({"status": "progress", "received_bytes": 200, "chunk_index": 1})

        self.assertEqual(state.status, "progress")
        self.assertEqual(state.received_bytes, 400)
        self.assertEqual(state.chunk_index, 2)
        self.assertEqual(state.progress_percent, 40.0)

    def test_captures_error_message_for_failed_transfer(self):
        state = TransferAckState(total_bytes=1_000)

        state.apply_message({"status": "error", "message": "disk full"})

        self.assertEqual(state.status, "failed")
        self.assertEqual(state.message, "disk full")


class SendBackpressureTests(unittest.TestCase):
    def test_blocks_when_websocket_queue_or_peer_lag_is_too_large(self):
        pressure = SendBackpressure(queue_soft_limit=8_000, peer_in_flight_limit=8_000)

        self.assertFalse(
            pressure.can_send(queue_size=7_800, chunk_size=512, sent_bytes=2_000, peer_received_bytes=2_000)
        )
        self.assertFalse(
            pressure.can_send(queue_size=0, chunk_size=512, sent_bytes=20_000, peer_received_bytes=4_000)
        )
        self.assertTrue(
            pressure.can_send(queue_size=1_000, chunk_size=512, sent_bytes=6_000, peer_received_bytes=4_000)
        )


if __name__ == "__main__":
    unittest.main()
