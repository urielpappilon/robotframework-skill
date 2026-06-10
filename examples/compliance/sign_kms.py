"""KMS-backed checkpoint signing for the compliance chain (skill/v0.1.12 D19).

ILLUSTRATIVE — the boto3/KMS calls below are not exercised in CI (no AWS creds).
Treat the API shape as documentation until you run it against your account or a
moto stub. The listener calls sign_chain_head() at end_suite ONLY (never
per-event — a KMS round-trip per event would serialize the run on network
latency). The per-record SHA-256 chain stays local; KMS signs only the head.

Offline verification needs NO KMS access: export the public key once
(`aws kms get-public-key`) and verify the signature locally with the matching
algorithm.
"""
import json
import os
import sys

# Pin the algorithm so sign and offline-verify agree. ECDSA_SHA_256 pairs with
# an asymmetric ECC_NIST_P256 KMS key; for RSA keys use RSASSA_PKCS1_V1_5_SHA_256.
SIGNING_ALGORITHM = "ECDSA_SHA_256"


def sign_chain_head(sink_path, head_hex):
    """Sign the current chain head digest with AWS KMS and append a checkpoint.

    head_hex is the hex SHA-256 of the last chained record (MessageType=DIGEST).
    Requires env COMPLIANCE_KMS_KEY_ID (a key id/alias/ARN). No key material is
    ever committed.
    """
    key_id = os.environ.get("COMPLIANCE_KMS_KEY_ID")
    if not key_id:
        sys.stderr.write("[sign_kms] COMPLIANCE_KMS_KEY_ID unset; skipping "
                         "checkpoint signature (chain stays hash-only).\n")
        return
    try:
        import boto3
    except ImportError:
        sys.stderr.write("[sign_kms] boto3 unavailable; skipping signature.\n")
        return
    kms = boto3.client("kms")
    resp = kms.sign(
        KeyId=key_id,
        Message=bytes.fromhex(head_hex),
        MessageType="DIGEST",
        SigningAlgorithm=SIGNING_ALGORITHM,
    )
    checkpoint = {
        "type": "kms_checkpoint",
        "head": head_hex,
        "algorithm": SIGNING_ALGORITHM,
        "signature": resp["Signature"].hex(),
        "key_id": key_id,
    }
    cp_path = sink_path + ".checkpoints"
    with open(cp_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(checkpoint, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


def verify_checkpoint_offline(checkpoint, public_key_der):
    """Verify a checkpoint signature with a pre-exported public key (no KMS).

    public_key_der: the SubjectPublicKeyInfo DER from `aws kms get-public-key`.
    Returns True/False. Requires the `cryptography` package.
    """
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    from cryptography.hazmat.primitives import hashes, serialization
    pub = serialization.load_der_public_key(public_key_der)
    digest = bytes.fromhex(checkpoint["head"])
    try:
        pub.verify(
            bytes.fromhex(checkpoint["signature"]),
            digest,
            ec.ECDSA(utils.Prehashed(hashes.SHA256())),
        )
        return True
    except Exception:
        return False
