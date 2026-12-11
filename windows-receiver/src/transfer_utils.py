from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import re
from typing import Any


PARTIAL_DIR_NAME = ".wameed-partial"


def partial_path(save_dir: str, transfer_id: str) -> str:
    """مكان الملف الجزئي لنقل وارد: مفتاحه معرّف النقل لا اسم الملف.

    يبقى داخل مجلد الحفظ نفسه كي يكون نقله إلى اسمه النهائي فوريًا (os.replace)
    دون نسخ عبر الأقراص.
    """
    return os.path.join(save_dir, PARTIAL_DIR_NAME, f"{_safe_partial_key(transfer_id)}.part")


_SAFE_KEY = re.compile(r"[A-Za-z0-9_-]{1,80}")


def _safe_partial_key(transfer_id: str) -> str:
    """المعرّف قادم من الشبكة: يُستعمل كما هو إن كان آمنًا، وإلا تُستعمل بصمته
    (فلا يخرج عن المجلد، ولا يتصادم معرّفان مختلفان)."""
    raw = str(transfer_id or "")
    if _SAFE_KEY.fullmatch(raw):
        return raw
    return "x-" + hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:32]


def prepare_resume(part_path: str, total_size: int, chunk_size: int) -> int:
    """يجهّز الملف الجزئي للاستئناف ويرجع الموضع الذي يُكمل منه المرسل."""
    if not os.path.exists(part_path):
        return 0
    size = os.path.getsize(part_path)
    if total_size > 0 and size > total_size:
        # أكبر من الملف نفسه: ليس بقية هذا النقل، فلا يُبنى عليه.
        os.remove(part_path)
        return 0
    # المستقبِل يعدّ القطع، فلا بد أن يبدأ الاستئناف على حدّ قطعة كاملة؛
    # بقايا قطعة نصف مكتوبة تُقصّ ويعيد المرسل إرسالها كاملة.
    step = max(1, int(chunk_size))
    aligned = (size // step) * step
    if aligned != size:
        os.truncate(part_path, aligned)
    return aligned


def parse_dropped_paths(drop_data: str) -> list[str]:
    """Parse TkinterDnD payloads containing braced and plain file paths."""
    if not drop_data or not drop_data.strip():
        return []
    matches = re.findall(r"\{([^}]*)\}|(\S+)", drop_data)
    return [braced or plain for braced, plain in matches if (braced or plain)]


@dataclass
class TransferAckState:
    total_bytes: int
    received_bytes: int = 0
    chunk_index: int = 0
    total_chunks: int = 0
    status: str = "preparing"
    message: str = ""

    def apply_message(self, message: dict[str, Any]) -> None:
        status = str(message.get("status") or self.status or "preparing")
        self.status = "failed" if status == "error" else status

        received = _coerce_int(
            message.get("received_bytes", message.get("received", self.received_bytes)),
            self.received_bytes,
        )
        self.received_bytes = max(self.received_bytes, received)

        chunk_index = _coerce_int(message.get("chunk_index", self.chunk_index), self.chunk_index)
        self.chunk_index = max(self.chunk_index, chunk_index)

        total_chunks = _coerce_int(message.get("total_chunks", self.total_chunks), self.total_chunks)
        self.total_chunks = max(self.total_chunks, total_chunks)

        if "message" in message:
            self.message = str(message.get("message") or "")

    @property
    def progress_percent(self) -> float:
        if self.total_bytes <= 0:
            return 100.0 if self.status == "saved" else 0.0
        return max(0.0, min(100.0, (self.received_bytes / self.total_bytes) * 100.0))


@dataclass(frozen=True)
class SendBackpressure:
    queue_soft_limit: int
    peer_in_flight_limit: int

    def can_send(
        self,
        *,
        queue_size: int,
        chunk_size: int,
        sent_bytes: int,
        peer_received_bytes: int,
    ) -> bool:
        peer_lag = max(0, sent_bytes - peer_received_bytes)
        return (
            queue_size + chunk_size < self.queue_soft_limit
            and peer_lag < self.peer_in_flight_limit
        )


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
