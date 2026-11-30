"""Provider-neutral OCI runtime contract for later runtime adapters."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class RuntimeInstance:
    """Provider-neutral runtime instance descriptor."""

    instance_id: str
    state: str


@runtime_checkable
class ContainerRuntime(Protocol):
    """Minimal infrastructure boundary; no Docker SDK types escape this interface."""

    async def create(
        self, *, image: str, name: str, cpu_limit: float, memory_bytes: int
    ) -> RuntimeInstance:
        """Create a runtime instance from an image with CPU and memory limits."""

    async def start(self, instance_id: str) -> None:
        """Start the instance identified by the runtime provider."""

    async def stop(self, instance_id: str, *, timeout_seconds: int) -> None:
        """Stop the instance within the given grace period."""

    async def inspect(self, instance_id: str) -> RuntimeInstance:
        """Read the provider's current state for the instance."""

    async def remove(self, instance_id: str) -> None:
        """Remove the instance from the runtime provider."""
