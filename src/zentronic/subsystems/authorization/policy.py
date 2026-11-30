"""Deterministic deny-by-default authorization policy primitives."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Principal:
    """Authenticated subject and organization scope."""

    user_id: UUID
    organization_id: UUID


@dataclass(frozen=True, slots=True)
class Grant:
    """Explicit action/resource grant within one organization."""

    organization_id: UUID
    subject_id: UUID
    action: str
    resource_type: str


class AuthorizationDenied(PermissionError):
    """Raised when a protected operation has no matching explicit grant."""


class AuthorizationService:
    """Evaluate explicit grants; identity or organization membership is not enough."""

    def authorize(
        self,
        principal: Principal,
        *,
        action: str,
        resource_type: str,
        grants: tuple[Grant, ...],
    ) -> None:
        """Raise on absent or mismatched grants."""

        allowed = any(
            grant.organization_id == principal.organization_id
            and grant.subject_id == principal.user_id
            and grant.action == action
            and grant.resource_type == resource_type
            for grant in grants
        )
        if not allowed:
            raise AuthorizationDenied("The requested operation is not authorized")


@dataclass(frozen=True, slots=True)
class ServicePrincipal:
    """Authenticated non-human service identity and its delegated scopes."""

    service_identity_id: UUID
    organization_id: UUID
    scopes: frozenset[str]
