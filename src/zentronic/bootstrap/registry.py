"""Deterministic lifecycle registry for trusted platform subsystems."""

from collections.abc import Iterable
from enum import StrEnum
import logging
from typing import Protocol

logger = logging.getLogger(__name__)


class Subsystem(Protocol):
    """Contract implemented by trusted, statically packaged platform modules.

    Attributes:
        name: Stable identifier used by the application and its dependency graph.
        dependencies: Names of subsystems that must initialize and start first.

    """

    name: str
    dependencies: tuple[str, ...]

    async def initialize(self, container: object) -> None:
        """Bind the subsystem to its application dependencies before startup.

        Args:
            container: Application-owned dependency container.

        """

    async def start(self) -> None:
        """Start the initialized subsystem after its dependencies have started."""

    async def stop(self) -> None:
        """Release resources acquired during initialization or startup."""

    async def health_check(self) -> dict[str, object]:
        """Report a readiness result with a boolean healthy field and no sensitive details.

        Returns:
            A readiness mapping with a boolean healthy field and optional safe diagnostics.

        """


class SubsystemState(StrEnum):
    """Lifecycle state for a registered subsystem."""

    REGISTERED = "registered"
    INITIALIZING = "initializing"
    INITIALIZED = "initialized"
    STARTED = "started"
    FAILED = "failed"


class SubsystemRegistry:
    """Validate dependency graphs and manage ordered subsystem lifecycles."""

    def __init__(self, modules: Iterable[Subsystem] = ()) -> None:
        """Register the initial trusted subsystems, rejecting duplicate names.

        Args:
            modules: Trusted subsystems to register before starting the application.

        Raises:
            ValueError: If a subsystem name is empty or already registered.

        """

        self._modules: dict[str, Subsystem] = {}
        self._states: dict[str, SubsystemState] = {}
        self._order: list[str] = []
        for module in modules:
            self.register(module)

    def register(self, module: Subsystem) -> None:
        """Register one trusted module, rejecting duplicate names.

        Args:
            module: Trusted subsystem to register before lifecycle startup.

        Raises:
            ValueError: If its name is empty or already registered.

        """

        if not module.name or module.name in self._modules:
            raise ValueError(f"Invalid or duplicate subsystem name: {module.name!r}")
        self._modules[module.name] = module
        self._states[module.name] = SubsystemState.REGISTERED

    def resolve_order(self) -> tuple[str, ...]:
        """Return deterministic topological order or reject missing/cyclic edges.

        Returns:
            Subsystem names in dependency-first order, also saved for lifecycle operations.

        Raises:
            ValueError: If a dependency is unknown or a cycle exists.

        """

        temporary: set[str] = set()
        permanent: set[str] = set()
        ordered: list[str] = []

        def visit(name: str) -> None:
            if name in permanent:
                return
            if name in temporary:
                raise ValueError(f"Subsystem dependency cycle includes {name!r}")
            if name not in self._modules:
                raise ValueError(f"Unknown subsystem dependency: {name!r}")
            temporary.add(name)
            for dependency in sorted(self._modules[name].dependencies):
                visit(dependency)
            temporary.remove(name)
            permanent.add(name)
            ordered.append(name)

        for name in sorted(self._modules):
            visit(name)
        self._order = ordered
        return tuple(ordered)

    async def initialize_and_start(self, container: object) -> None:
        """Initialize and start modules; roll back every acquired module on failure.

        Initialize all modules before starting any, in dependency order. Include
        partially initialized modules in rollback. The caller must serialize
        lifecycle operations.

        Args:
            container: Application-owned dependencies passed to each subsystem.

        Raises:
            ValueError: If the dependency graph is invalid.
            BaseExceptionGroup: If startup and rollback both fail.

        """

        order = self.resolve_order()
        try:
            for name in order:
                # Mark the module before calling initialize so rollback also invokes
                # stop() when initialization acquires resources and then raises.
                self._states[name] = SubsystemState.INITIALIZING
                await self._modules[name].initialize(container)
                self._states[name] = SubsystemState.INITIALIZED
            for name in order:
                await self._modules[name].start()
                self._states[name] = SubsystemState.STARTED
        except BaseException as startup_error:
            try:
                await self.stop()
            except BaseException as shutdown_error:
                raise BaseExceptionGroup(
                    "Subsystem startup failed and rollback encountered errors",
                    [startup_error, shutdown_error],
                ) from None
            raise

    async def stop(self) -> None:
        """Stop started/initialized modules in reverse dependency order.

        Attempt every eligible cleanup, including partially initialized modules,
        and reset their states even if cleanup fails.

        Raises:
            BaseExceptionGroup: If one or more subsystem cleanup operations fail.

        """

        errors: list[BaseException] = []
        for name in reversed(self._order):
            if self._states.get(name) in {
                SubsystemState.STARTED,
                SubsystemState.INITIALIZED,
                SubsystemState.INITIALIZING,
            }:
                try:
                    await self._modules[name].stop()
                except BaseException as exc:
                    logger.error(
                        "Subsystem shutdown failed",
                        extra={"subsystem": name, "error_type": type(exc).__name__},
                    )
                    errors.append(exc)
                finally:
                    self._states[name] = SubsystemState.REGISTERED
        if errors:
            raise BaseExceptionGroup("One or more subsystem shutdowns failed", errors)

    async def health(self) -> dict[str, dict[str, object]]:
        """Return module lifecycle and health without leaking configuration.

        Convert ordinary health-check exceptions to unhealthy results and log only
        subsystem names and exception classes.

        Returns:
            Readiness mappings keyed by subsystem name in resolved dependency order.

        """

        result: dict[str, dict[str, object]] = {}
        for name in self._order:
            module = self._modules[name]
            if self._states[name] != SubsystemState.STARTED:
                result[name] = {"state": self._states[name].value, "healthy": False}
            else:
                try:
                    result[name] = await module.health_check()
                except Exception as exc:
                    logger.warning(
                        "Subsystem health check failed",
                        extra={"subsystem": name, "error_type": type(exc).__name__},
                    )
                    result[name] = {"healthy": False, "state": "health_check_failed"}
        return result
