"""Deny-by-default authorization policy tests."""

from uuid import uuid4

import pytest

from zentronic.subsystems.authorization.policy import (
    AuthorizationDenied,
    AuthorizationService,
    Grant,
    Principal,
)


def test_explicit_matching_grant_is_required() -> None:
    """Matching principal, organization, action, and resource permits operation."""

    user_id, org_id = uuid4(), uuid4()
    principal = Principal(user_id=user_id, organization_id=org_id)
    grant = Grant(org_id, user_id, "read", "artifact")
    AuthorizationService().authorize(
        principal, action="read", resource_type="artifact", grants=(grant,)
    )


def test_other_organization_grant_does_not_authorize() -> None:
    """A grant from another tenant cannot cross the organization boundary."""

    principal = Principal(user_id=uuid4(), organization_id=uuid4())
    grant = Grant(uuid4(), principal.user_id, "read", "artifact")
    with pytest.raises(AuthorizationDenied):
        AuthorizationService().authorize(
            principal, action="read", resource_type="artifact", grants=(grant,)
        )
