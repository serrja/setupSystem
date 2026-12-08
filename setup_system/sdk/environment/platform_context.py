"""Platform facts prepared by an installed provider."""

from __future__ import annotations

from collections.abc import Callable

from setup_system.sdk.environment.environment_service import EnvironmentService
from setup_system.sdk.paths import UserPaths


class PlatformContext:
    def __init__(
        self, user: UserPaths, environment: EnvironmentService, package_environment: dict[str, str]
    ) -> None:
        self.user = user
        self.environment = environment
        self.package_environment = package_environment.copy()


type PlatformFactory = Callable[[], PlatformContext]
