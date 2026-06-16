#!/usr/bin/env python3
"""Fail if a repo's guard/reconcile copies differ from the canonical hashes."""
import hashlib
import json
import sys
from pathlib import Path


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def check(expected, root):
    """expected: {filename: sha256}; root: dir holding the copies.
    Return a list of drift descriptions (empty = clean)."""
    root = Path(root)
    bad = []
    for name, want in expected.items():
        f = root / name
        if not f.exists() or sha256_file(f) != want:
            bad.append(f"guard drift: {name}")
    return bad


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    hashes = json.loads(Path(argv[0]).read_text())   # GUARD_HASHES (json)
    root = Path(argv[1])
    bad = check(hashes, root)
    for b in bad:
        print(b)
    if bad:
        print("check_guard_drift: DRIFT — public guard copy != canonical", file=sys.stderr)
        return 1
    print("check_guard_drift: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
