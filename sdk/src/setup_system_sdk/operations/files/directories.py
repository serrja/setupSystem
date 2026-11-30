from pathlib import Path

from platformdirs import user_cache_path, user_config_path, user_data_path, user_state_path

from setup_system_sdk.operations.files.user_storage import inside_home


def user_directories() -> dict[str, Path]:
    return {
        k: inside_home(p)
        for k, p in {
            "config": user_config_path(),
            "data": user_data_path(),
            "state": user_state_path(),
            "cache": user_cache_path(),
        }.items()
    }
