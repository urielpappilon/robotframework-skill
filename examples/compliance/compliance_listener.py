"""Production ListenerV3 compliance / audit-trail listener (skill/v0.1.12 D5).

SHA-256 hash-chained, append-only, tamper-evident audit log of RF run events.
Register (RF 3+ keyword-arg form):

    robot --listener \
      examples/compliance/compliance_listener.py:sink_path=audit/run.jsonl:worker_id=0 \
      tests/

Under pabot, pass per-worker identity so each worker owns its own chain:

    pabot --listener \
      examples/compliance/compliance_listener.py:sink_path=audit/run.jsonl \
      tests/   # worker_id defaults to $PABOTQUEUEINDEX

Verify afterwards:  python3 examples/compliance/verify_chain.py audit/run.w0.jsonl

Defaults to end_test+end_suite; add :subscribe=end_test,end_suite,end_keyword for
keyword granularity (multiplies hash+write cost on the hot path).
"""
import hashlib
import json
import os
import signal
import subprocess
import sys

GENESIS = b"\x00" * 32


class ComplianceListener:
    ROBOT_LISTENER_API_VERSION = 3

    def __init__(self, sink_path, worker_id=None, subscribe="end_test,end_suite",
                 signing_backend="none"):
        if worker_id is None:
            worker_id = os.environ.get("PABOTQUEUEINDEX", "0")
        self.worker_id = str(worker_id)
        self.sink_path = self._worker_path(sink_path, self.worker_id)
        self.events = {e.strip() for e in subscribe.split(",") if e.strip()}
        self.signing_backend = signing_backend
        self.prev_hash = GENESIS
        os.makedirs(os.path.dirname(self.sink_path) or ".", exist_ok=True)
        # Append-only; per-worker suffix guarantees no cross-worker sharing.
        self.sink = open(self.sink_path, "a", encoding="utf-8")
        self._terminating = False
        self._check_append_only()
        self._install_sigterm()

    @staticmethod
    def _worker_path(sink_path, worker_id):
        base, ext = os.path.splitext(sink_path)
        return f"{base}.w{worker_id}{ext or '.jsonl'}"

    def _check_append_only(self):
        if not sys.platform.startswith("linux"):
            sys.stderr.write(
                f"[compliance] NOTE: chattr +a self-check skipped on "
                f"{sys.platform} (Linux-only).\n")
            return
        try:
            out = subprocess.run(["lsattr", self.sink_path],
                                 capture_output=True, text=True, timeout=5)
            attrs = out.stdout.split()[0] if out.stdout else ""
            if "a" not in attrs:
                sys.stderr.write(
                    f"[compliance] WARNING: {self.sink_path} is not append-only "
                    f"(chattr +a). Audit integrity then relies on sink-side "
                    f"enforcement.\n")
        except (FileNotFoundError, IndexError, OSError, subprocess.SubprocessError):
            sys.stderr.write(
                "[compliance] WARNING: could not verify append-only attribute "
                "(lsattr unavailable).\n")

    def _install_sigterm(self):
        try:
            signal.signal(signal.SIGTERM, self._on_sigterm)
        except (ValueError, OSError):
            pass  # not main thread / unsupported — degrade silently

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

    def end_test(self, data, result):
        if "end_test" in self.events:
            self._append({"type": "end_test", "name": data.name,
                          "status": result.status})
        self._flush_durable()  # flush boundary

    def end_keyword(self, data, result):
        if "end_keyword" in self.events:  # opt-in; no per-event fsync
            self._append({"type": "end_keyword", "name": data.name,
                          "status": result.status})

    def end_suite(self, data, result):
        if "end_suite" in self.events:
            self._append({"type": "end_suite", "name": data.name,
                          "status": result.status})
        self._flush_durable()
        if self.signing_backend == "kms":
            self._sign_checkpoint()

    def close(self):
        if not self.sink.closed:
            self._flush_durable()
            self.sink.close()

    def _sign_checkpoint(self):
        # D19: sign the chain head at suite-end only (never per-event). No-op
        # unless examples/compliance/sign_kms.py + AWS creds are present.
        try:
            from sign_kms import sign_chain_head
        except ImportError:
            sys.stderr.write("[compliance] signing_backend=kms but sign_kms "
                             "unavailable; chain stays hash-only.\n")
            return
        sign_chain_head(self.sink_path, self.prev_hash.hex())


# RF resolves a path-imported listener by matching an attribute to the file
# stem (case-insensitively, underscores significant). This alias lets
# `--listener .../compliance_listener.py:...` instantiate ComplianceListener
# instead of falling back to the module ("Modules do not take arguments").
compliance_listener = ComplianceListener
