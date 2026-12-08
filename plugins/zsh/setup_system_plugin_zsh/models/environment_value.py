"""Environment input constraints for Zsh startup commands."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from setup_system.sdk.plugins import Inputs


class EnvironmentValue(Inputs):
    """Subclasses narrow names, values and scopes for a specific native action."""

    name: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")
    value: str = Field(max_length=1024)
    scope: Literal["command"] = Field(
        default="command", description="Apply this value only to the selected command."
    )

    @model_validator(mode="after")
    def validate_environment(self) -> Self:
        if (
            self.name
            in {
                "SHELL",
                "PATH",
                "HOME",
                "IFS",
                "ENV",
                "BASH_ENV",
                "GNUMAKEFLAGS",
                "SHELLOPTS",
                "CDPATH",
            }
            or self.name.startswith(("MAKE", "PYTHON", "LD_", "DYLD_", "BASH", "SETUP_SYSTEM_"))
            or "\x00" in self.value
        ):
            raise ValueError("Reserved executor environment")
        return self
