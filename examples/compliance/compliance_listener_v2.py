"""V2 ListenerAPI variant of the compliance listener (skill/v0.1.12 D12).

For toolchains pinned to the V2 listener API (e.g. older RF <=6.x). V2 is
deprecated but not removed (still runs on RF 7+); prefer the V3 listener
(compliance_listener.py) unless you are constrained to V2. The hash-chain,
durability, per-worker sink, and SIGTERM logic are IDENTICAL to V3 — only the
hook signatures differ (dict-form `attributes`, not model objects).

    robot --listener \
      examples/compliance/compliance_listener_v2.py:sink_path=audit/run.jsonl \
      tests/
"""
import hashlib
import json
import os
import signal
import sys

GENESIS = b"\x00" * 32


class ComplianceListenerV2:
    ROBOT_LISTENER_API_VERSION = 2

    def __init__(self, sink_path, worker_id=None, subscribe="end_test,end_suite"):
        if worker_id is None:
            worker_id = os.environ.get("PABOTQUEUEINDEX", "0")
        self.worker_id = str(worker_id)
        base, ext = os.path.splitext(sink_path)
        self.sink_path = f"{base}.w{self.worker_id}{ext or '.jsonl'}"
        self.events = {e.strip() for e in subscribe.split(",") if e.strip()}
        self.prev_hash = GENESIS
        os.makedirs(os.path.dirname(self.sink_path) or ".", exist_ok=True)
        self.sink = open(self.sink_path, "a", encoding="utf-8")
        self._terminating = False
        if not sys.platform.startswith("linux"):
            sys.stderr.write("[compliance-v2] NOTE: chattr +a self-check "
                             "skipped (Linux-only).\n")
        try:
            signal.signal(signal.SIGTERM, self._on_sigterm)
        except (ValueError, OSError):
            pass

    def _on_sigterm(self, signum, frame):
        if self._terminating:
            return
        self._terminating = True
        self._flush_durable()
        try:
            self.sink.close()
        finally:
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            os.kill(os.getpid(), signal.SIGTERM)

    def _flush_durable(self):
        if self.sink.closed:
            return
        self.sink.flush()
        os.fsync(self.sink.fileno())

    def _append(self, event):
        payload = json.dumps(event, sort_keys=True).encode()
        h = hashlib.sha256(self.prev_hash + payload).digest()
        record = {"event": event, "hash": h.hex(),
                  "prev": self.prev_hash.hex(), "worker": self.worker_id}
        self.sink.write(json.dumps(record, sort_keys=True) + "\n")
        self.prev_hash = h

    # V2 hook signatures: dict-form `attributes`, not model objects.
    def end_test(self, name, attributes):
        if "end_test" in self.events:
            self._append({"type": "end_test", "name": name,
                          "status": attributes.get("status")})
        self._flush_durable()

    def end_keyword(self, name, attributes):
        if "end_keyword" in self.events:
            self._append({"type": "end_keyword", "name": name,
                          "status": attributes.get("status")})

    def end_suite(self, name, attributes):
        if "end_suite" in self.events:
            self._append({"type": "end_suite", "name": name,
                          "status": attributes.get("status")})
        self._flush_durable()

    def close(self):
        if not self.sink.closed:
            self._flush_durable()
            self.sink.close()


# RF resolves a path-imported listener by matching an attribute to the file
# stem (case-insensitively, underscores significant). This alias lets
# `--listener .../compliance_listener_v2.py:...` instantiate ComplianceListenerV2
# instead of falling back to the module ("Modules do not take arguments").
compliance_listener_v2 = ComplianceListenerV2
