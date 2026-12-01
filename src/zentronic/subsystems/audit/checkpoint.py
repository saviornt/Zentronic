"""Offline-verifiable, externally stored audit-chain checkpoints."""

import base64
from datetime import UTC, datetime
import hashlib
import json
from typing import Any, Literal
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey, MLDSA65PublicKey

from zentronic.subsystems.audit.service import _GENESIS_HASH, _event_digest

AuditSignatureAlgorithm = Literal["ed25519", "ml-dsa-65"]

_FORMAT = "zentronic-audit-export-v1"
_PQC_FORMAT = "zentronic-audit-export-v2"
_PQC_SCOPE = "platform-audit-ledger"
_PQC_SIGNATURE_SIZE = 3309


def _canonical_json(value: object) -> bytes:
    """Serialize signed values deterministically."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def _public_key_fingerprint(key: Ed25519PublicKey) -> str:
    """Return the SHA-256 fingerprint of the raw Ed25519 public key."""
    raw = key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return hashlib.sha256(raw).hexdigest()


def _pqc_key_fingerprint(key: MLDSA65PublicKey) -> str:
    """Return the SHA-384 fingerprint of the DER SubjectPublicKeyInfo."""
    encoded = key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha384(encoded).hexdigest()


def create_signed_export(
    events: list[Any],
    private_key_pem: bytes,
    *,
    algorithm: AuditSignatureAlgorithm = "ed25519",
) -> dict[str, Any]:
    """Build a complete event export anchored by an operator-signed checkpoint.

    Args:
        events: Complete persisted audit history, sorted by this function.
        private_key_pem: Operator-controlled unencrypted PEM signing key.
        algorithm: Operator-selected algorithm and corresponding document format.

    Returns:
        JSON-compatible export containing the events, checkpoint and signature.

    Raises:
        ValueError: If the key is invalid or chain integrity verification fails.
        TypeError: If an encrypted key requires an unsupported password.

    """
    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    if algorithm == "ed25519" and isinstance(private_key, Ed25519PrivateKey):
        version, format_name, signature_name = 1, _FORMAT, "Ed25519"
        fingerprint = _public_key_fingerprint(private_key.public_key())
    elif algorithm == "ml-dsa-65" and isinstance(private_key, MLDSA65PrivateKey):
        version, format_name, signature_name = 2, _PQC_FORMAT, "ML-DSA-65"
        fingerprint = _pqc_key_fingerprint(private_key.public_key())
    else:
        raise ValueError("Audit checkpoint signing key does not match the selected algorithm")
    ordered = sorted(events, key=lambda event: (event.created_at, str(event.id)))
    previous_hash = _GENESIS_HASH
    exported_events: list[dict[str, object]] = []
    for event in ordered:
        expected_hash = _event_digest(
            event_id=event.id,
            organization_id=event.organization_id,
            principal_id=event.principal_id,
            action=event.action,
            outcome=event.outcome,
            request_id=event.request_id,
            detail=event.detail,
            created_at=event.created_at,
            previous_hash=event.previous_hash,
        )
        if event.previous_hash != previous_hash or event.event_hash != expected_hash:
            raise ValueError("Audit event chain integrity verification failed")
        exported_events.append(
            {
                "id": str(event.id),
                "organization_id": str(event.organization_id) if event.organization_id else None,
                "principal_id": str(event.principal_id) if event.principal_id else None,
                "action": event.action,
                "outcome": event.outcome,
                "request_id": event.request_id,
                "detail": event.detail,
                "previous_hash": event.previous_hash,
                "event_hash": event.event_hash,
                "created_at": event.created_at.isoformat(),
            }
        )
        previous_hash = event.event_hash

    checkpoint: dict[str, object] = {
        "version": version,
        "checkpointed_at": datetime.now(UTC).isoformat(),
        "event_count": len(exported_events),
        "first_event_id": exported_events[0]["id"] if exported_events else None,
        "last_event_id": exported_events[-1]["id"] if exported_events else None,
        "chain_head_hash": previous_hash,
    }
    if version == 2:
        checkpoint.update(
            {
                "format": format_name,
                "signature_algorithm": signature_name,
                "public_key_fingerprint": fingerprint,
                "scope": _PQC_SCOPE,
                "events_sha512": hashlib.sha512(_canonical_json(exported_events)).hexdigest(),
            }
        )
    signature = private_key.sign(_canonical_json(checkpoint))
    return {
        "format": format_name,
        "checkpoint": checkpoint,
        "signature": base64.b64encode(signature).decode("ascii"),
        "signature_algorithm": signature_name,
        "public_key_fingerprint": fingerprint,
        "events": exported_events,
    }


def verify_signed_export(
    document: dict[str, Any],
    public_key_pem: bytes,
    *,
    algorithm: AuditSignatureAlgorithm = "ed25519",
) -> tuple[bool, str]:
    """Verify the checkpoint signature, exported event chain, and signed head metadata.

    Args:
        document: Exported JSON object; its contents are untrusted.
        public_key_pem: Independently trusted public key in PEM form.
        algorithm: Verification policy selected independently of the export document.

    Returns:
        Verification outcome and diagnostic message; no database access is needed.

    Raises:
        ValueError: If the configured public key is invalid or mismatches the selected algorithm.

    """
    if not isinstance(document, dict):
        return False, "Audit export must be a JSON object"
    public_key = serialization.load_pem_public_key(public_key_pem)
    if algorithm == "ed25519" and isinstance(public_key, Ed25519PublicKey):
        version, format_name, signature_name = 1, _FORMAT, "Ed25519"
        signature_size = 64
        fingerprint = _public_key_fingerprint(public_key)
    elif algorithm == "ml-dsa-65" and isinstance(public_key, MLDSA65PublicKey):
        version, format_name, signature_name = 2, _PQC_FORMAT, "ML-DSA-65"
        signature_size = _PQC_SIGNATURE_SIZE
        fingerprint = _pqc_key_fingerprint(public_key)
    else:
        raise ValueError("Audit checkpoint verification key does not match the selected algorithm")
    if (
        document.get("format") != format_name
        or document.get("signature_algorithm") != signature_name
    ):
        return False, "Unsupported audit export format or signature algorithm"
    checkpoint = document.get("checkpoint")
    if not isinstance(checkpoint, dict) or checkpoint.get("version") != version:
        return False, "Unsupported audit checkpoint version"
    if document.get("public_key_fingerprint") != fingerprint:
        return False, "Audit checkpoint public-key fingerprint mismatch"
    if version == 2 and (
        checkpoint.get("format") != format_name
        or checkpoint.get("signature_algorithm") != signature_name
        or checkpoint.get("public_key_fingerprint") != fingerprint
        or checkpoint.get("scope") != _PQC_SCOPE
    ):
        return False, "Audit checkpoint policy metadata is invalid"

    events = document.get("events")
    signature_text = document.get("signature")
    if not isinstance(events, list):
        return False, "Audit export is missing checkpoint or events"
    if not isinstance(signature_text, str):
        return False, "Audit export is missing its signature"
    if len(signature_text) != 4 * ((signature_size + 2) // 3):
        return False, "Audit checkpoint signature is invalid"
    try:
        signature = base64.b64decode(signature_text, validate=True)
        if len(signature) != signature_size:
            return False, "Audit checkpoint signature is invalid"
        public_key.verify(signature, _canonical_json(checkpoint))
    except ValueError, TypeError, InvalidSignature:
        return False, "Audit checkpoint signature is invalid"

    previous_hash = _GENESIS_HASH
    for item in events:
        if not isinstance(item, dict):
            return False, "Audit export contains an invalid event"
        try:
            event_id = UUID(item["id"])
            organization_id = UUID(item["organization_id"]) if item["organization_id"] else None
            principal_id = UUID(item["principal_id"]) if item["principal_id"] else None
            created_at = datetime.fromisoformat(item["created_at"])
            previous_event_hash = item["previous_hash"]
            event_hash = item["event_hash"]
            expected = _event_digest(
                event_id=event_id,
                organization_id=organization_id,
                principal_id=principal_id,
                action=item["action"],
                outcome=item["outcome"],
                request_id=item["request_id"],
                detail=item["detail"],
                created_at=created_at,
                previous_hash=previous_event_hash,
            )
        except KeyError, TypeError, ValueError:
            return False, "Audit export contains a malformed event"
        if previous_event_hash != previous_hash or event_hash != expected:
            return False, "Exported audit event chain is invalid"
        previous_hash = event_hash

    expected_count = checkpoint.get("event_count")
    expected_first = events[0]["id"] if events else None
    expected_last = events[-1]["id"] if events else None
    if (
        expected_count != len(events)
        or checkpoint.get("first_event_id") != expected_first
        or checkpoint.get("last_event_id") != expected_last
        or checkpoint.get("chain_head_hash") != previous_hash
    ):
        return False, "Exported events do not match the signed checkpoint"
    if (
        version == 2
        and checkpoint.get("events_sha512") != hashlib.sha512(_canonical_json(events)).hexdigest()
    ):
        return False, "Exported events do not match the signed manifest digest"
    return True, "Audit export signature and event chain verified"
