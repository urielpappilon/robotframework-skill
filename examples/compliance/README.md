# Compliance audit-trail listener — runnable reference

A production ListenerV3 that writes a **SHA-256 hash-chained, append-only,
tamper-evident** audit log of Robot Framework run events, plus a verifier that
replays the chain and detects tampering. This is the real implementation behind
[`listeners-and-hooks.md` Pattern D](../../skills/robotframework/references/listeners-and-hooks.md#pattern-d--compliance--audit-trail-listener-pattern).

## Start here — pick your variant

Most teams want the **V3 production listener** in this directory. The two other
variants exist for specific constraints:

- **V3 production listener — `compliance_listener.py`** (this file). The default.
  `ROBOT_LISTENER_API_VERSION = 3`, the current RF listener API. Use this unless
  you have a reason not to.
- **V2 variant — `compliance_listener_v2.py`** (added in D12). For toolchains
  pinned to the legacy ListenerV2 API (`ROBOT_LISTENER_API_VERSION = 2`), where
  the V3 `data`/`result` argument shape isn't available. Same hash-chain core,
  V2 hook signatures.
- **KMS-signed checkpoint backend — `sign_kms.py`** (added in D19). Anchors the
  chain *head* with a cloud-KMS signature at suite-end (`signing_backend=kms`),
  so a deleted tail is detectable (see Limitation below). Optional; the listener
  runs hash-only without it.

## Register / run (V3, RF 7.4.2)

RF maps `--listener file.py:key=value:key2=value2` to keyword-argument calls on
the listener class (RF 3+), so registration is just the `--listener` line:

```bash
robot --listener \
  examples/compliance/compliance_listener.py:sink_path=audit/run.jsonl:worker_id=0 \
  examples/compliance/tests/audit_smoke.robot
```

The actual file written is suffixed per worker: `sink_path=audit/run.jsonl`
with `worker_id=0` produces `audit/run.w0.jsonl`. This per-worker suffix is what
keeps parallel workers from sharing (and serializing) one chain.

### Under pabot (per-worker chains)

Do **not** pass `worker_id` — it defaults to `$PABOTQUEUEINDEX`, so each worker
owns its own chain automatically:

```bash
pabot --listener \
  examples/compliance/compliance_listener.py:sink_path=audit/run.jsonl \
  examples/compliance/tests/   # worker 0 → audit/run.w0.jsonl, worker 1 → run.w1.jsonl, …
```

Never use one global chain across pabot workers: serializing every worker's
writes through a single chain destroys parallelism. Verify each worker chain
independently, then time-correlate via event order — there is no global ordering.

### Subscription (default vs opt-in)

Default subscription is `end_test,end_suite`. To capture per-keyword events, opt
in explicitly:

```bash
robot --listener \
  examples/compliance/compliance_listener.py:sink_path=audit/run.jsonl:subscribe=end_test,end_suite,end_keyword \
  examples/compliance/tests/
```

`end_keyword` is **hot-path-costly**: it multiplies the hash + write volume on
every keyword. On a 50-test suite this is easily thousands of records. Budget it
against the listener-overhead figure in
[`listeners-and-hooks.md §Anti-patterns`](../../skills/robotframework/references/listeners-and-hooks.md#anti-patterns)
— the "Listener + perf measurement" entry puts listener overhead at ~5–15%, and
per-keyword subscription sits at the high end of that. Keep the default unless an
auditor specifically requires keyword-level granularity.

## Verify

```bash
python3 examples/compliance/verify_chain.py audit/run.w0.jsonl
```

Exit-code contract:

- **exit 0** — chain intact. Also returned for a benign truncated **final** line
  (a clean-shutdown / SIGTERM gap); the verifier prints a `WARNING` and confirms
  the chain is intact through the prior line.
- **exit 1** — tamper: a mid-chain hash/prev mismatch, or an unparseable line
  that is **not** the final line.
- **exit 2** — usage error (e.g. missing argument).

## Durability & SIGTERM

Writes are buffered, not synced per record. The listener calls
`flush() + os.fsync()` at the `end_test` boundary (and on `end_suite`), so a
crash loses at most the records since the last test boundary — never a
half-written record mid-chain.

On **SIGTERM** the handler is re-entrancy-safe: it sets a `_terminating` flag,
performs one durable flush, closes the sink, then restores the default SIGTERM
disposition and re-raises so the process still terminates normally. It never
calls `close()` mid-write, and a second SIGTERM during shutdown is a no-op.

## Append-only enforcement

The audit file should be append-only at the storage layer so even the writing
process can't rewrite history:

- **Linux**: `chattr +a audit/run.w0.jsonl` (the immutable-append attribute).
- **WORM / object storage**: object-lock / write-once retention (MinIO
  object-lock, NetApp SnapLock, S3 Object Lock).

On startup the listener runs a **Linux-only** `lsattr` self-check and **warns**
(never fails) if the append-only attribute is missing. Off Linux — e.g. a macOS
contributor running the smoke suite — the self-check is skipped with a NOTE on
stderr, not an error:

```
[compliance] NOTE: chattr +a self-check skipped on darwin (Linux-only).
```

So the example runs everywhere; the hard append-only guarantee is a deployment
(Linux/WORM) concern, not a precondition for running the listener.

## Limitation: tail truncation

Chain replay detects **mutation** of any record and **corruption** of any
non-final line. It cannot detect a **deleted tail** — if an attacker removes
whole records from the *end*, the shorter chain still verifies cleanly, because
each remaining record still hashes correctly against its predecessor. The
verifier deliberately treats a truncated final line as a clean-shutdown gap
(exit 0) for exactly the same reason it can't distinguish that from deletion.

The defense is to anchor the chain **head** out-of-band: the D19 KMS-signed
checkpoint (`sign_kms.py`, `signing_backend=kms`) signs the head hash at
suite-end, so a verifier comparing the signed head against the replayed head
detects a removed tail. Hash-chaining + a signed checkpoint together give you
both tamper-evidence and tail-truncation detection.

## KMS-signed checkpoint (`sign_kms.py`, `signing_backend=kms`)

> **Illustrative — unverified in CI.** The boto3/KMS calls in `sign_kms.py`
> are *not* exercised by the repo's tests (no AWS credentials in CI). Treat the
> AWS API shape as documentation until you run it against your own account (or a
> `moto` stub). The default path below — no signing backend, no creds — *is*
> exercised: it no-ops with a stderr warning and never touches AWS.

**Default is hash-only, no creds required.** The listener's `signing_backend`
defaults to `none`, so an unconfigured run produces the local SHA-256 chain and
nothing else — no AWS dependency, no credentials. This is what the smoke suite
and CI run.

**Enable signing** by passing `:signing_backend=kms` and setting the key in the
environment (no key material is ever committed):

```bash
export COMPLIANCE_KMS_KEY_ID=alias/your-compliance-signing-key   # id / alias / ARN
robot --listener \
  examples/compliance/compliance_listener.py:sink_path=audit/run.jsonl:signing_backend=kms \
  examples/compliance/tests/audit_smoke.robot
```

If `signing_backend=kms` is set but `COMPLIANCE_KMS_KEY_ID` is unset (or `boto3`
is not installed), `sign_chain_head()` writes a `[sign_kms] ...` warning to
stderr and returns — the chain stays hash-only and the run does not fail. So you
can register the backend everywhere and only the credentialed environment
actually signs.

**Suite-end only — never per-event.** Signing is a network round-trip to KMS.
The listener calls `sign_chain_head()` from `end_suite` against the *single*
chain head (`self.prev_hash.hex()`); it never signs per record. A KMS call per
event would serialize the whole run on network latency — the exact anti-pattern
the per-worker, hash-only chain exists to avoid. The local SHA-256 chain remains
the integrity primitive on every record; KMS only anchors the periodic head so a
**deleted tail** (which replay alone cannot detect — see *Limitation* above)
becomes detectable.

**Pinned signing algorithm.** `SIGNING_ALGORITHM = "ECDSA_SHA_256"` is fixed in
`sign_kms.py` so the signer and the offline verifier agree without negotiation.
It pairs with an asymmetric `ECC_NIST_P256` KMS key; for an RSA key use
`RSASSA_PKCS1_V1_5_SHA_256`. The signed digest is the chain head
(`MessageType="DIGEST"`), not the raw bytes — KMS signs the hash directly.

Each signed checkpoint is appended as one JSON line to a sidecar file,
`<sink_path>.checkpoints` (e.g. `audit/run.w0.jsonl.checkpoints`), holding the
head hash, the algorithm, the hex signature, and the key id.

**Offline verify needs no KMS access.** Export the public key once with
`aws kms get-public-key` (the `SubjectPublicKeyInfo` DER) and stash it. Then
`verify_checkpoint_offline(checkpoint, public_key_der)` checks a checkpoint
signature locally with the `cryptography` package — no AWS call, no KMS
permission, at verify time. Auditors can validate the anchor without any standing
access to your signing key.

**HSM / PKCS#11 is the same shape, different backend.** Swapping AWS KMS for an
on-prem HSM (or any PKCS#11 token) keeps this design unchanged — sign the head
digest at suite-end, pin the algorithm, verify offline with the exported public
key; only the `sign_chain_head()` backend call changes.

## V2 listener-API variant (`compliance_listener_v2.py`)

**Who needs it:** teams whose toolchain is pinned to the **legacy ListenerV2
API** (`ROBOT_LISTENER_API_VERSION = 2`) — typically older RF ≤6.x setups, or a
shared listener base class that other V2 listeners already extend. If you are
free to choose, use the V3 listener above; this file exists only for the pinned
case.

**Version facts (so nobody guesses wrong):**

- **V3 is RF 3.0+** — the V3 listener API has been available since Robot
  Framework 3.0, *not* "RF 4+". The V3 listener above runs on every supported RF.
- **V2 is deprecated but not removed.** RF deprecated the V2 listener API in
  favor of V3, but it is **still functional on RF 7+** — `compliance_listener_v2.py`
  runs unchanged on the same RF 7.4.2 used for the V3 example. "Deprecated" here
  means "prefer V3," not "won't load."

**The only real difference — hook signatures.** V2 hooks receive a test/suite
**name plus a flat `attributes` dict**, where V3 hooks receive `data`/`result`
**model objects**. So the status read changes from an attribute access to a dict
lookup:

```python
# V3 (compliance_listener.py): model objects
def end_test(self, data, result):
    ... data.name ... result.status ...

# V2 (compliance_listener_v2.py): name + attributes dict
def end_test(self, name, attributes):
    ... name ... attributes.get("status") ...
```

`end_test` / `end_suite` / `end_keyword` all take `(name, attributes)` and read
status via `attributes.get("status")`. Everything else — the SHA-256 hash chain,
the buffered-write + `fsync`-on-boundary durability, the per-worker `.w<id>` sink
(`$PABOTQUEUEINDEX`), and the re-entrancy-safe SIGTERM handler — is **identical**
to the V3 listener.

**Same chain, same verifier.** Because the record format is byte-for-byte the
same, V2 records verify with the **same** `verify_chain.py` and the same
exit-code contract — there is no V2-specific verifier:

```bash
robot --listener \
  examples/compliance/compliance_listener_v2.py:sink_path=audit/run.jsonl \
  examples/compliance/tests/audit_smoke.robot
python3 examples/compliance/verify_chain.py audit/run.w0.jsonl
```

Registration, the `:key=value` arg form, the per-worker suffix, and the pabot
`$PABOTQUEUEINDEX` default all work exactly as documented for V3 above.

## Files

- `compliance_listener.py` — the V3 listener (this directory's headline).
- `compliance_listener_v2.py` — the V2 listener-API variant (same chain + verifier).
- `sign_kms.py` — KMS-signed suite-end checkpoint backend (`signing_backend=kms`);
  illustrative boto3 path (unverified in CI), offline public-key verify.
- `verify_chain.py` — replay + tamper detection CLI.
- `tests/audit_smoke.robot` — a 3-test synthetic suite to exercise the listener.
- A gating test ships in the development repo (runs in the
  repo's unittest suite).
