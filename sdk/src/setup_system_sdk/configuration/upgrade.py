"""Convert a saved profile only for an explicitly invoked upgrade worker."""

from setup_system_sdk.configuration.settings import PluginSettings
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import FailureReport, OperationError
from setup_system_sdk.contracts.transport import UpgradeSettingsReply, UpgradeSettingsRequest


def convert_profile(
    request: UpgradeSettingsRequest, model: type[PluginSettings]
) -> UpgradeSettingsReply:
    convert = model.upgrades.get(request.source_version)
    if convert is None:
        raise OperationError(
            FailureReport(
                code=ErrorCode.CONFIGURATION_INVALID,
                message=f"{request.plugin_id} declares no settings converter from "
                f"schema {request.source_version} to {model.schema_version}.",
                hint="Restore the compatible plugin release or a verified profile backup.",
            )
        )
    values = convert(request.saved)
    model.model_validate(values)
    return UpgradeSettingsReply(settings=values)
