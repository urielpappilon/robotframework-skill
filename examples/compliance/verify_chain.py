#!/usr/bin/env python3
"""Replay a compliance audit chain and detect tampering (skill/v0.1.12 D5).

Exit 0 = chain intact (incl. a benign truncated final line from a clean
SIGTERM/crash). Exit 1 = tamper (mid-chain hash/prev mismatch or unparseable
non-final line). Exit 2 = usage error.

Limitation: a *deleted* tail (whole records removed from the end) cannot be
detected by replay alone — anchor the chain head with a signed checkpoint
(see D19 / sign_kms.py) to defend against tail truncation.
"""
import argparse
import hashlib
import json
import sys

GENESIS = b"\x00" * 32


def verify(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        sys.stderr.write(f"usage error: audit chain not found: {path}\n")
        return 2
    prev = GENESIS
    n = len(lines)
    for i, line in enumerate(lines):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            if i == n - 1:
                sys.stderr.write(
                    f"WARNING: truncated final line {i + 1} "
                    f"(clean-shutdown gap); chain intact through line {i}.\n")
                return 0
            sys.stderr.write(f"TAMPER: unparseable mid-chain line {i + 1}.\n")
            return 1
        payload = json.dumps(record["event"], sort_keys=True).encode()
        h = hashlib.sha256(prev + payload).digest()
        if h.hex() != record.get("hash") or record.get("prev") != prev.hex():
            sys.stderr.write(f"TAMPER: hash/prev mismatch at line {i + 1}.\n")
            return 1
        prev = h
    print(f"OK: {n} record(s) verified; chain intact.")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Verify a compliance audit chain.")
    ap.add_argument("sink_path", help="path to the .jsonl audit chain")
    args = ap.parse_args()
    sys.exit(verify(args.sink_path))


if __name__ == "__main__":
    main()
