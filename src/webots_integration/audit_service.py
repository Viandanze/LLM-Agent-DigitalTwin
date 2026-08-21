"""
audit_service.py — Tamper-evident audit chain (Week24 Day4).

Every decision the AI engine makes — L1 triggers, L2 verdicts, reroutes,
issued commands, received acks, auth failures — is appended to a JSONL
file where each record carries `prev_hash` and `hash`:

    hash[n] = SHA256( hash[n-1] || canonical_json(record[n]) )

Modifying or deleting any historical record breaks every subsequent
hash, which makes the log self-verifying — the same construction as a
blockchain header chain or git's commit DAG, at the scale of one file.

Why hash-chained audit matters for a robot fleet: when an incident
happens ("the robot braked in the middle of the corridor"), the first
question is always WHO ordered it — the human operator, the AI engine,
or the watchdog. A plain log can be edited after the fact; a chained
log cannot (not without redoing the whole tail).
"""

import hashlib
import json
import os
import threading
import time


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


class AuditService:
    """Append-only, hash-chained JSONL audit log."""

    def __init__(self, log_path="logs/audit/audit.jsonl",
                 max_memory=256, autosave=True):
        self.log_path = log_path
        self.autosave = autosave
        self._lock = threading.Lock()
        self._seq = 0
        self._prev_hash = "GENESIS"
        self._memory = []          # recent records for the Web panel
        self._max_memory = max_memory
        os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
        self._load_tail()

    # ------------------------------------------------------------------

    def append(self, event_type: str, payload: dict) -> dict:
        """Append one record. Thread-safe. Returns the stored record."""
        with self._lock:
            self._seq += 1
            record = {
                "seq": self._seq,
                "ts": time.time(),
                "type": event_type,          # CMD_ISSUED / ANOMALY_L1 / ...
                "payload": payload,
                "prev_hash": self._prev_hash,
            }
            record["hash"] = hashlib.sha256(
                (self._prev_hash + _canonical(record)).encode("utf-8")
            ).hexdigest()
            self._prev_hash = record["hash"]
            self._memory.append(record)
            if len(self._memory) > self._max_memory:
                del self._memory[: len(self._memory) - self._max_memory]
            if self.autosave:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(_canonical(record) + "\n")
            return record

    def tail(self, n=20):
        with self._lock:
            return list(self._memory[-n:])

    def verify_chain(self, log_path=None) -> dict:
        """Recompute the whole chain on disk. Returns verification result."""
        path = log_path or self.log_path
        if not os.path.exists(path):
            return {"valid": False, "reason": "NO_LOG_FILE", "records": 0}
        prev = "GENESIS"
        count = 0
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    return {"valid": False, "reason": "CORRUPT_JSON",
                            "records": count}
                if rec.get("prev_hash") != prev:
                    return {"valid": False, "reason": "BROKEN_LINK",
                            "records": count, "bad_seq": rec.get("seq")}
                expect = hashlib.sha256(
                    (prev + _canonical({k: v for k, v in rec.items()
                                        if k != "hash"})).encode("utf-8")
                ).hexdigest()
                if rec.get("hash") != expect:
                    return {"valid": False, "reason": "HASH_MISMATCH",
                            "records": count, "bad_seq": rec.get("seq")}
                prev = rec["hash"]
                count += 1
        return {"valid": True, "reason": "OK", "records": count}

    # ------------------------------------------------------------------

    def _load_tail(self):
        """Resume seq/prev_hash from an existing log (crash recovery)."""
        if not os.path.exists(self.log_path):
            return
        last = None
        with open(self.log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        last = json.loads(line)
                    except ValueError:
                        continue
        if last:
            self._seq = last.get("seq", 0)
            self._prev_hash = last.get("hash", "GENESIS")
            self._memory = [last]


# ---------------------------------------------------------------------------
# Event type vocabulary (kept here so engine/receiver/tests agree)
# ---------------------------------------------------------------------------

EVT_CMD_ISSUED       = "CMD_ISSUED"        # engine sent a signed command
EVT_CMD_ACK          = "CMD_ACK"           # receiver ack observed
EVT_ANOMALY_L1       = "ANOMALY_L1"        # instant detector fired
EVT_ANOMALY_CONFIRM  = "ANOMALY_L2_CONFIRM"
EVT_ANOMALY_VETO     = "ANOMALY_L2_VETO"
EVT_REROUTE          = "REROUTE"           # congestion reroute planned
EVT_CONGESTION_CLEAR = "CONGESTION_CLEAR"
EVT_AUTH_FAIL        = "AUTH_FAIL"         # receiver rejected bad signature
EVT_WATCHDOG         = "WATCHDOG"          # heartbeat gap observed
EVT_ENGINE_START     = "ENGINE_START"
EVT_ENGINE_STOP      = "ENGINE_STOP"

