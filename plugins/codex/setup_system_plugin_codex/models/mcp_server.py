from __future__ import annotations

from pydantic import AnyHttpUrl, Field, field_validator

from setup_system_plugin_codex.models.project import Project


class McpServer(Project):
    name: str = Field(
        description="Name the MCP server entry in the selected Codex configuration.",
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_-]*$",
        title="MCP server name",
    )
    url: AnyHttpUrl = Field(
        description="Enter the approved HTTPS endpoint for this MCP server.",
        title="Reviewed HTTPS MCP endpoint",
        max_length=2048,
    )
    enable: bool = Field(
        description="Enable this server in the selected Codex configuration.",
        default=False,
        title="Enable this server for the selected scope",
    )

    @field_validator("url")
    @classmethod
    def https_endpoint(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        if (
            value.scheme != "https"
            or value.username
            or value.password
            or value.query
            or value.fragment
        ):
            raise ValueError(
                "Choose a public HTTPS endpoint without credentials, queries or fragments"
            )
        return value
