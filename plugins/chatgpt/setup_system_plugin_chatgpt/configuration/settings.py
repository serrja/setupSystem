"""Settings for the install-only extension."""

from pydantic_settings import SettingsConfigDict

from setup_system.sdk.configuration import PluginSettings, plugin_env_prefix


class Settings(PluginSettings):
    model_config = SettingsConfigDict(env_prefix=plugin_env_prefix("chatgpt"))
