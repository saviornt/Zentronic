"""Provider-neutral OCI runtime contract for later runtime adapters."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class RuntimeInstance:
    """Provider-neutral runtime instance descriptor.

    Attributes:
        instance_id: Opaque identifier assigned by the runtime provider.
        state: Provider-reported lifecycle state.

    """

    instance_id: str
    state: str


@runtime_checkable
class ContainerRuntime(Protocol):
    """Minimal infrastructure boundary; no Docker SDK types escape this interface."""

    async def create(
        self, *, image: str, name: str, cpu_limit: float, memory_bytes: int
    ) -> RuntimeInstance:
        """Create a runtime instance from an image with resource limits.

        Args:
            image: Image reference understood by the provider.
            name: Requested instance name.
            cpu_limit: CPU allocation limit.
            memory_bytes: Memory allocation limit in bytes.

        Returns:
            Descriptor of the created instance.

        """

    async def start(self, instance_id: str) -> None:
        """Start the instance identified by the runtime provider.

        Args:
            instance_id: Provider-assigned instance identifier.

        """

    async def stop(self, instance_id: str, *, timeout_seconds: int) -> None:
        """Stop the instance within the given grace period.

        Args:
            instance_id: Provider-assigned instance identifier.
            timeout_seconds: Requested graceful shutdown interval in seconds.

        """

    async def inspect(self, instance_id: str) -> RuntimeInstance:
        """Read the provider's current state for the instance.

        Args:
            instance_id: Provider-assigned instance identifier.

        Returns:
            Current instance descriptor.

        """

    async def remove(self, instance_id: str) -> None:
        """Remove the instance from the runtime provider.

        Args:
            instance_id: Provider-assigned instance identifier.

        """
