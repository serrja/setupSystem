"""Prepare subscription-scoped Happ imports through the public routing format."""

from __future__ import annotations

import base64
import os
from importlib.resources import files as package_files
from pathlib import Path
from urllib.parse import urlsplit

from setup_plugin_linux.files.cleanup import file_removal, remove_file
from setup_plugin_linux.files.publication import FilePublication
from setup_plugin_linux.files.user_storage import inside_home

from setup_plugin_happ.enums import PluginAction
from setup_plugin_happ.models import (
    ForgetAll,
    ForgetSubscription,
    PublicRoute,
    Route,
    Subscription,
    SubscriptionID,
)
from setup_system.sdk.access import SecretUnavailableError, read_secret
from setup_system.sdk.environment import EnvironmentService
from setup_system.sdk.paths import AppPathSettings, PathService
from setup_system.sdk.plugins import (
    ActionServices,
    Inputs,
    Outcome,
    Plan,
    PluginContext,
    Resource,
    Result,
    run_sync,
)
from setup_system.sdk.settings import PluginSettings


def root() -> Path:
    service = PathService()
    _, app = service.resolve_current(
        EnvironmentService.snapshot_current(), settings=AppPathSettings()
    )
    return inside_home(service.for_plugin(app, "happ").config_dir / "subscriptions")


def subscription_file(key: str) -> Path:
    return inside_home(root() / key / "subscription.json")


def read_subscription(key: str) -> Subscription:
    path = subscription_file(key)
    if not path.is_file() or path.stat().st_size > 4096:
        raise ValueError("Select an existing local subscription")
    record = Subscription.model_validate_json(path.read_bytes())
    if record.subscription != key:
        raise ValueError("Subscription record identity differs")
    return record


def route_export(action: Route) -> tuple[Path, bytes]:
    record = read_subscription(action.subscription)
    if record.source_type == "provider-json":
        raise ValueError("The provider owns JSON subscription routing")
    if action.domain is None and action.network is None and action.domestic_dns is None:
        raise ValueError("Choose a domain, an IP network or a domestic DNS address")
    path = inside_home(root() / record.subscription / f"{action.route_name}.happ")
    prefix = b"happ://routing/add/"
    if path.exists():
        if path.stat().st_size > 65536:
            raise ValueError("Route exceeds size limit")
        prior = path.read_bytes().removesuffix(b"\n")
        if not prior.startswith(prefix):
            raise ValueError("Route contains an unrecognized import")
        old = PublicRoute.model_validate_json(base64.b64decode(prior[len(prefix) :], validate=True))
        if old.name != action.route_name:
            raise ValueError("Route name differs")
        data = old.model_dump(by_alias=True)
    else:
        data = PublicRoute(Name=action.route_name, DomainStrategy=action.strategy).model_dump(
            by_alias=True
        )
    data["DomainStrategy"] = action.strategy
    if action.domestic_dns is not None:
        data.update(DomesticDNSType="DoU", DomesticDNSIP=str(action.domestic_dns))
    for suffix, value in (
        ("Sites", f"full:{action.domain.lower()}" if action.domain else None),
        ("Ip", str(action.network) if action.network else None),
    ):
        if value is None:
            continue
        for disposition in ("Direct", "Proxy", "Block"):
            group = data[disposition + suffix]
            if disposition.lower() == action.disposition:
                group[:] = [item for item in group if item != value]
                group.insert(0 if action.position == "first" else len(group), value)
            else:
                group[:] = [rule for rule in group if rule != value]
    valid = PublicRoute.model_validate(data)
    encoded = base64.b64encode(valid.model_dump_json(by_alias=True, exclude_none=True).encode())
    return path, prefix + encoded + b"\n"


class PluginActions(ActionServices):
    package_folder = Path(str(package_files("setup_plugin_happ").joinpath("resources")))

    executable = "/usr/bin/happ"

    def __init__(self, context: PluginContext | None = None) -> None:
        super().__init__(context)
        self.publication = FilePublication(self.files, lambda path: 0o600, False)

    def files(self, action_id: str, settings: PluginSettings, inputs: Inputs) -> dict[Path, bytes]:
        if action_id == PluginAction.SAVE_SUBSCRIPTION:
            subscription = Subscription.model_validate(inputs.model_dump())
            return {
                subscription_file(subscription.subscription): subscription.model_dump_json(
                    indent=2, exclude_none=True
                ).encode()
                + b"\n"
            }
        if action_id == PluginAction.EXPORT_ROUTE:
            path, content = route_export(Route.model_validate(inputs.model_dump()))
            return {path: content}
        raise ValueError("Unexpected subscription action")

    def removal(self, subscriptions: list[str]) -> Plan:
        if len(set(subscriptions)) != len(subscriptions):
            raise ValueError("Select each subscription once")
        rows = []
        for subscription in subscriptions:
            read_subscription(subscription)
            directory = root() / subscription
            for path in sorted(directory.iterdir()):
                if path.name != "subscription.json" and path.suffix != ".happ":
                    continue
                rows.extend(file_removal(path).resources)
        return Plan(
            outcome=Outcome.READY if rows else Outcome.NO_CHANGES,
            summary="Forget the selected local subscription and route files",
            resources=rows,
        )

    async def plan_removal(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None,
    ) -> Plan:
        subscriptions = (
            [ForgetSubscription.model_validate(inputs.model_dump()).subscription]
            if action_id == PluginAction.FORGET_LOCAL
            else ForgetAll.model_validate(inputs.model_dump()).subscriptions
        )
        return await run_sync(self.removal, subscriptions)

    @staticmethod
    def manual_plan(action_id: str, record: Subscription) -> Plan:
        handoffs = {
            PluginAction.IMPORT: (
                "Open Happ, choose +, and enter the URL from your secret store in the "
                "subscription dialog."
            ),
            PluginAction.UPDATE_SUBSCRIPTION: (
                "In Happ, open this subscription and choose its refresh action."
            ),
            PluginAction.REMOVE_SUBSCRIPTION: (
                "In Happ, select this subscription and confirm its removal. This also "
                "removes its routes and cached geofiles."
            ),
            PluginAction.RECONNECT: (
                "In Happ, verify the chosen subscription and route, then confirm "
                "Reconnect when ready. Remote access may be interrupted."
            ),
        }
        if record.url_handling == "enter-in-happ":
            handoffs.update(
                {
                    PluginAction.IMPORT: "Choose + in Happ and enter the URL directly in Happ.",
                    PluginAction.UPDATE_SUBSCRIPTION: (
                        "Open the subscription in Happ, enter its current URL directly in "
                        "the native dialog when prompted, and refresh it."
                    ),
                }
            )
        return Plan(
            outcome=Outcome.NEEDS_USER_ACTION,
            summary=f"{record.title}. {handoffs[PluginAction(action_id)]}",
        )

    @staticmethod
    async def validate_url(record: Subscription) -> Plan | None:
        if record.url_reference is None:
            return None
        try:
            secret = await read_secret("happ", record.url_reference)
            raw = secret.get_secret_value()
            url = urlsplit(raw)
            valid = (
                len(raw) <= 8192
                and url.scheme == "https"
                and bool(url.hostname)
                and not url.username
                and not url.password
                and not url.fragment
                and url.port in {None, 443}
                and all(ch.isprintable() and not ch.isspace() for ch in raw)
            )
        except (ValueError, SecretUnavailableError):
            valid = False
        if not valid:
            return Plan(
                outcome=Outcome.BLOCKED,
                summary=(
                    "Enter a valid HTTPS subscription URL in the system keyring, or choose "
                    "enter-in-happ to supply the URL in Happ on each import."
                ),
            )
        return None

    async def plan_subscription(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None,
    ) -> Plan:
        record = Subscription.model_validate(inputs.model_dump())
        blocked = await self.validate_url(record)
        return blocked or await self.publication.plan(action_id, settings, inputs, context)

    async def plan_route(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None,
    ) -> Plan:
        route = Route.model_validate(inputs.model_dump())
        record = await run_sync(read_subscription, route.subscription)
        if record.source_type == "provider-json":
            return Plan(
                outcome=Outcome.BLOCKED,
                summary="This JSON subscription supplies its routing profile",
            )
        return await self.publication.plan(action_id, settings, inputs, context)

    async def plan_manual(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None,
    ) -> Plan:
        selected = SubscriptionID.model_validate(inputs.model_dump())
        record = await run_sync(read_subscription, selected.subscription)
        if action_id in {PluginAction.IMPORT, PluginAction.UPDATE_SUBSCRIPTION}:
            blocked = await self.validate_url(record)
            if blocked:
                return blocked
        return self.manual_plan(action_id, record)

    async def choices(
        self,
        provider: str,
        query: str,
        settings: PluginSettings,
        context: PluginContext | None = None,
    ) -> list[str] | None:
        if provider != "subscriptions":
            raise ValueError(f"Unknown Happ choice provider {provider}")

        def list_ids() -> list[str] | None:
            directory = root()
            if not directory.is_dir():
                return None
            result = []
            with os.scandir(directory) as rows:
                for entry in rows:
                    if query.casefold() in entry.name.casefold() and entry.is_dir(
                        follow_symlinks=False
                    ):
                        if (Path(entry.path) / "subscription.json").is_file():
                            result.append(read_subscription(entry.name).subscription)
            return sorted(result) or None

        return await run_sync(list_ids)

    async def execute_removal(
        self,
        action_id: str,
        settings: PluginSettings,
        inputs: Inputs,
        plan: Plan,
        context: PluginContext,
    ) -> Result:
        return await run_sync(self.remove_records, plan)

    def remove_records(self, plan: Plan) -> Result:
        done: list[Resource] = []
        for row in plan.resources:
            path = Path(row.identity)
            candidate = file_removal(path)
            if (
                candidate.resources != [row]
                or remove_file(path, candidate).outcome != Outcome.CHANGED
            ):
                return Result(
                    outcome=Outcome.PARTIAL,
                    message="Review remaining subscription records",
                    resources=done,
                )
            done.append(row.model_copy(update={"verified": True}))
        return Result(outcome=Outcome.CHANGED, message="Local records removed", resources=done)

    async def observe_removal(
        self,
        plan: Plan,
        settings: PluginSettings,
        inputs: Inputs,
        context: PluginContext | None = None,
    ) -> Result:
        ok = await run_sync(lambda: all(not os.path.lexists(r.identity) for r in plan.resources))
        return Result.observed(
            outcome=Outcome.COMPLETE if ok else Outcome.PARTIAL,
            message="Inspected the reviewed local records",
            resources=plan.resources,
        )

    async def observe_route(
        self, plan: Plan, settings: PluginSettings, inputs: Inputs, context: PluginContext | None
    ) -> Result:
        result = await self.publication.verify(plan, settings, inputs)
        if result.outcome == Outcome.COMPLETE:
            return Result.observed(
                outcome=Outcome.NEEDS_USER_ACTION,
                resources=[r.model_copy(update={"verified": True}) for r in plan.resources],
                message=(
                    "Route export verified. In Happ select this subscription, import the exported "
                    "routing link, and check the named profile. Reconnect separately to "
                    "activate changes."
                ),
            )
        return result
