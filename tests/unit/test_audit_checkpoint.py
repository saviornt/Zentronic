"""Unit acceptance for externally signed audit exports."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

from zentronic.subsystems.audit.checkpoint import create_signed_export, verify_signed_export
from zentronic.subsystems.audit.service import _GENESIS_HASH, _event_digest


def _key_pair(
    private_key: Ed25519PrivateKey | MLDSA65PrivateKey | None = None,
) -> tuple[bytes, bytes]:
    """Return an unencrypted test key pair in PEM format."""
    if private_key is None:
        private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def _events() -> list[Any]:
    """Create a two-event valid chain using the production canonical digest."""
    from types import SimpleNamespace

    first = SimpleNamespace(
        id=uuid4(),
        organization_id=None,
        principal_id=None,
        action="acceptance.audit.created",
        outcome="success",
        request_id=None,
        detail=None,
        created_at=datetime.now(UTC),
        previous_hash=_GENESIS_HASH,
        event_hash="",
    )
    first.event_hash = _event_digest(
        event_id=first.id,
        organization_id=first.organization_id,
        principal_id=first.principal_id,
        action=first.action,
        outcome=first.outcome,
        request_id=first.request_id,
        detail=first.detail,
        created_at=first.created_at,
        previous_hash=first.previous_hash,
    )
    second = SimpleNamespace(
        id=uuid4(),
        organization_id=uuid4(),
        principal_id=uuid4(),
        action="acceptance.audit.denied",
        outcome="denied",
        request_id="request-2",
        detail="rotated_records=2",
        created_at=first.created_at + timedelta(microseconds=1),
        previous_hash=first.event_hash,
        event_hash="",
    )
    second.event_hash = _event_digest(
        event_id=second.id,
        organization_id=second.organization_id,
        principal_id=second.principal_id,
        action=second.action,
        outcome=second.outcome,
        request_id=second.request_id,
        detail=second.detail,
        created_at=second.created_at,
        previous_hash=second.previous_hash,
    )
    return [first, second]


def test_signed_export_verifies_offline_and_detects_event_tampering() -> None:
    """An offline verifier accepts the original export and rejects changed event data."""
    private_pem, public_pem = _key_pair()
    document = create_signed_export(_events(), private_pem)

    valid, message = verify_signed_export(document, public_pem)
    assert valid is True
    assert message == "Audit export signature and event chain verified"

    tampered = {**document, "events": [dict(item) for item in document["events"]]}
    tampered["events"][0]["action"] = "acceptance.audit.rewritten"
    valid, message = verify_signed_export(tampered, public_pem)
    assert valid is False
    assert message == "Exported audit event chain is invalid"


def test_signed_export_rejects_modified_checkpoint_and_wrong_key() -> None:
    """Checkpoint metadata is signed and tied to the configured public key."""
    private_pem, public_pem = _key_pair()
    other_private_pem, other_public_pem = _key_pair()
    document = create_signed_export(_events(), private_pem)

    changed_checkpoint = {**document, "checkpoint": dict(document["checkpoint"])}
    changed_checkpoint["checkpoint"]["event_count"] = 99
    assert verify_signed_export(changed_checkpoint, public_pem)[0] is False
    assert verify_signed_export(document, other_public_pem)[0] is False
    assert other_private_pem != private_pem


def test_signed_export_refuses_to_sign_a_broken_chain() -> None:
    """A signed checkpoint can never bless a chain that failed local verification."""
    private_pem, _ = _key_pair()
    events = _events()
    events[1].previous_hash = "f" * 64
    try:
        create_signed_export(events, private_pem)
    except ValueError as exc:
        assert str(exc) == "Audit event chain integrity verification failed"
    else:
        raise AssertionError("Expected broken audit chain to be rejected")


def test_empty_audit_history_has_a_verifiable_genesis_checkpoint() -> None:
    """A new deployment can establish its initial signed checkpoint before first event."""
    private_pem, public_pem = _key_pair()
    document = create_signed_export([], private_pem)
    assert document["checkpoint"]["event_count"] == 0
    assert document["checkpoint"]["chain_head_hash"] == _GENESIS_HASH
    assert verify_signed_export(document, public_pem)[0] is True


def test_signed_export_rejects_unsupported_checkpoint_version() -> None:
    """Offline verification rejects checkpoint schema versions it does not understand."""
    private_pem, public_pem = _key_pair()
    document = create_signed_export(_events(), private_pem)
    document["checkpoint"]["version"] = 2

    valid, message = verify_signed_export(document, public_pem)
    assert valid is False
    assert message == "Unsupported audit checkpoint version"


def test_signed_export_rejects_malformed_document_and_event() -> None:
    """Malformed JSON shapes return verification failures instead of raising."""
    private_pem, public_pem = _key_pair()
    document = create_signed_export(_events(), private_pem)

    assert verify_signed_export([], public_pem) == (
        False,
        "Audit export must be a JSON object",
    )
    malformed = {**document, "events": [dict(item) for item in document["events"]]}
    del malformed["events"][0]["event_hash"]
    assert verify_signed_export(malformed, public_pem) == (
        False,
        "Audit export contains a malformed event",
    )


def test_mldsa_audit_export_requires_matching_trust_policy_and_verifies_history() -> None:
    """Prefer an explicit PQ verification policy and retain historical Ed25519 verification."""
    private_pem, public_pem = _key_pair(MLDSA65PrivateKey.generate())
    _other_private_pem, other_public_pem = _key_pair(MLDSA65PrivateKey.generate())
    historical_private_pem, historical_public_pem = _key_pair()
    events = _events()
    document = create_signed_export(events, private_pem, algorithm="ml-dsa-65")
    historical = create_signed_export(events, historical_private_pem)

    assert document["format"] == "zentronic-audit-export-v2"
    assert document["checkpoint"]["scope"] == "platform-audit-ledger"
    assert verify_signed_export(document, public_pem, algorithm="ml-dsa-65")[0] is True
    assert verify_signed_export(document, other_public_pem, algorithm="ml-dsa-65")[0] is False
    assert verify_signed_export(historical, public_pem, algorithm="ml-dsa-65")[0] is False
    assert verify_signed_export(historical, historical_public_pem)[0] is True
    with pytest.raises(ValueError, match="selected algorithm"):
        verify_signed_export(document, historical_public_pem, algorithm="ml-dsa-65")
    with pytest.raises(ValueError, match="selected algorithm"):
        create_signed_export(events, historical_private_pem, algorithm="ml-dsa-65")
    with pytest.raises(ValueError, match="selected algorithm"):
        create_signed_export(events, private_pem)


def test_mldsa_audit_export_rejects_altered_metadata_signature_and_manifest() -> None:
    """Verify the signed scope and full event manifest with the expected algorithm."""
    private_pem, public_pem = _key_pair(MLDSA65PrivateKey.generate())
    document = create_signed_export(_events(), private_pem, algorithm="ml-dsa-65")
    assert verify_signed_export(document, public_pem, algorithm="ml-dsa-65")[0] is True

    for key, value in {
        "format": "zentronic-audit-export-v1",
        "signature_algorithm": "Ed25519",
        "signature": document["signature"][:-4],
    }.items():
        changed = {**document, key: value}
        assert verify_signed_export(changed, public_pem, algorithm="ml-dsa-65")[0] is False

    changed_checkpoint = {
        **document,
        "checkpoint": {**document["checkpoint"], "scope": "other-ledger"},
    }
    assert verify_signed_export(changed_checkpoint, public_pem, algorithm="ml-dsa-65")[0] is False

    changed_events = [
        {**document["events"][0], "untrusted_extra": "value"},
        *document["events"][1:],
    ]
    changed_manifest = {**document, "events": changed_events}
    assert verify_signed_export(changed_manifest, public_pem, algorithm="ml-dsa-65") == (
        False,
        "Exported events do not match the signed manifest digest",
    )
