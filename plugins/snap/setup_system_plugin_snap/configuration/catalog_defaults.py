"""Reviewed application identities and supported native architectures."""

from __future__ import annotations

from setup_system_plugin_snap.models.catalog_entry import CatalogEntry

STORE = "https://api.snapcraft.io/v2/snaps/info/"
CATALOG_ENTRIES = (
    CatalogEntry.model_validate(
        {
            "channel": "latest/stable",
            "confinement": "strict",
            "debian_packages": ["firefox-esr", "firefox"],
            "id": "firefox",
            "platforms": ["amd64", "arm64"],
            "publisher": "Mozilla",
            "publisher_id": "OgeoZuqQpVvSr9eGKJzNCrFGSaKXpkey",
            "publisher_validation": "verified",
            "removal": "Close Firefox before removal. Snap saves and verifies a snapshot "
            "of all users' application data. Export any browser data that is "
            "not synchronized.",
            "snap_id": "3wdHCAVyZEmYsCMFDE9qt92UV8rC8Wdk",
            "source": "https://api.snapcraft.io/v2/snaps/info/",
            "title": "Firefox",
        }
    ),
    CatalogEntry.model_validate(
        {
            "channel": "latest/stable",
            "confinement": "classic",
            "debian_packages": ["neovim"],
            "id": "nvim",
            "platforms": ["amd64", "arm64"],
            "publisher": "neovim-snap",
            "publisher_id": "xVaaHob1vGNKkY1LxdpSIcoPnp7KpWxg",
            "publisher_validation": "unproven",
            "removal": "Close Neovim before removal. Snap saves and verifies a snapshot "
            "of all users' application data. User configuration outside Snap "
            "data remains under user control.",
            "snap_id": "iCEzvDZMvRrIWd5XLxgff6Tc6Zx20aeO",
            "source": "https://api.snapcraft.io/v2/snaps/info/",
            "title": "Neovim",
        }
    ),
    CatalogEntry.model_validate(
        {
            "channel": "latest/stable",
            "confinement": "classic",
            "debian_packages": ["obsidian"],
            "id": "obsidian",
            "platforms": ["amd64"],
            "publisher": "Obsidian",
            "publisher_id": "WfRJPqOpcF44N2eXtz8wK4LhCx7r7eHu",
            "publisher_validation": "unproven",
            "removal": "Close Obsidian before removal. Snap saves and verifies a snapshot "
            "of all users' application data. Vaults outside Snap data remain "
            "under user control.",
            "snap_id": "XSpRD8poWONFIT1z9TleS4XrS1u0MlfG",
            "source": "https://api.snapcraft.io/v2/snaps/info/",
            "title": "Obsidian",
        }
    ),
    CatalogEntry.model_validate(
        {
            "channel": "latest/stable",
            "confinement": "strict",
            "debian_packages": ["spotify-client", "spotify"],
            "id": "spotify",
            "platforms": ["amd64"],
            "publisher": "Spotify",
            "publisher_id": "Z7emHVerQzTDQrOcaLJ8wO1ir1NPl3fG",
            "publisher_validation": "verified",
            "removal": "Close Spotify before removal. Snap saves and verifies a snapshot "
            "of all users' application data. Account data remains managed by "
            "Spotify.",
            "snap_id": "pOBIoZ2LrCB3rDohMxoYGnbN14EHOgD7",
            "source": "https://api.snapcraft.io/v2/snaps/info/",
            "title": "Spotify",
        }
    ),
    CatalogEntry.model_validate(
        {
            "channel": "latest/stable",
            "confinement": "strict",
            "debian_packages": ["telegram-desktop"],
            "id": "telegram-desktop",
            "platforms": ["amd64", "arm64"],
            "publisher": "Telegram FZ-LLC",
            "publisher_id": "EXRxowJU0BSPUYQhLXu58z3mwKY33Hcp",
            "publisher_validation": "verified",
            "removal": "Close Telegram before removal. Snap saves and verifies a snapshot "
            "of all users' application data. Sign in, manage sessions and "
            "configure notifications inside Telegram Desktop.",
            "snap_id": "jpdoHqMd90M39DdH2JSZbeQxipqHtwLo",
            "source": "https://api.snapcraft.io/v2/snaps/info/",
            "title": "Telegram Desktop",
        }
    ),
)
