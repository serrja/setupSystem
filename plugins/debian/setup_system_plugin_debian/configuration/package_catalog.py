"""Reviewed package identities, suites and requirements for native operations."""

from __future__ import annotations

from types import MappingProxyType

from setup_system_plugin_debian.models.debian_release import DebianRelease
from setup_system_plugin_debian.models.idle_requirement import IdleRequirement
from setup_system_plugin_debian.models.package_policy import Packages

PACKAGE_CATALOG = MappingProxyType(
    {
        "chatgpt": Packages(names=("chatgpt",), vendor_source=True),
        "docker": Packages(names=("docker-cli", "docker.io", "jq"), service="docker.service"),
        "foot": Packages(names=("foot",)),
        "gh": Packages(names=("gh", "libglib2.0-bin"), vendor_source=True),
        "git": Packages(names=("git", "openssh-client"), retired_names=("gh", "libglib2.0-bin")),
        "greeter": Packages(
            names=("greetd", "gtkgreet", "cage"),
            requires_idle=IdleRequirement.model_validate(
                {"processes": ["greetd", "gtkgreet"], "service": "greetd.service"}
            ),
        ),
        "happ": Packages(
            names=("happ",),
            requires_idle=IdleRequirement.model_validate(
                {"processes": ["Happ", "happ"], "service": "happd.service"}
            ),
            release=DebianRelease.model_validate(
                {
                    "asset": {"amd64": "Happ.linux.x64.deb", "arm64": "Happ.linux.arm64.deb"},
                    "github": "Happ-proxy/happ-desktop",
                }
            ),
            service="happd.service",
        ),
        "hyprland": Packages(
            names=(
                "wofi",
                "mako-notifier",
                "thunar",
                "swaybg",
                "librsvg2-common",
                "wl-clipboard",
                "grim",
                "slurp",
                "cliphist",
                "libnotify-bin",
                "util-linux",
                "less",
                "network-manager",
                "network-manager-gnome",
                "pavucontrol",
                "pipewire-audio",
                "wireplumber",
                "playerctl",
                "xdg-desktop-portal",
                "xdg-desktop-portal-gtk",
                "xwayland",
                "fontconfig",
                "fonts-dejavu-core",
                "fonts-noto-core",
                "fonts-noto-color-emoji",
                "fonts-jetbrains-mono",
                "adwaita-icon-theme",
                "polkitd",
                "dbus-user-session",
                "qt6-wayland",
                "hyprland",
                "hyprland-guiutils",
                "hyprpolkitagent",
                "xdg-desktop-portal-hyprland",
                "libxkbcommon0",
                "libxkbcommon-x11-0",
                "libxkbregistry0",
                "hypridle",
            ),
            backports=(
                "hyprland",
                "hyprland-guiutils",
                "hyprpolkitagent",
                "xdg-desktop-portal-hyprland",
                "libxkbcommon0",
                "libxkbcommon-x11-0",
                "libxkbregistry0",
                "hypridle",
            ),
        ),
        "hyprlock": Packages(names=("hyprlock",), backports=("hyprlock",)),
        "plymouth": Packages(names=("plymouth", "plymouth-themes")),
        "python": Packages(names=("python3-venv",)),
        "regional": Packages(names=("locales", "console-setup", "xkb-data")),
        "snap": Packages(
            names=("snapd",), removal_guard="removal_guard.py", service="snapd.service"
        ),
        "waybar": Packages(names=("waybar",)),
        "zsh": Packages(names=("zsh",)),
    }
)
