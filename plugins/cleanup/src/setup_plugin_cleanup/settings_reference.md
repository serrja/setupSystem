# ⚙️ Cleanup settings reference

Generated from the plugin's Pydantic settings and action inputs.

## 🧭 Action contracts

| Action ID | Inputs | Step and version | Execution | Verification | File rollback |
| --- | --- | --- | --- | --- | --- |
| `remove` | `Candidates` | `cleanup/2` | Capability `system.package-cleanup` | Selected provider readback | — |
| `purge` | `PurgeCandidates` | `cleanup/2` | Capability `system.package-cleanup` | Selected provider readback | — |
| `autoremove` | `Candidates` | `cleanup/2` | Capability `system.package-cleanup` | Selected provider readback | — |

## ⚙️ Settings

This operation has no editable parameters.

## 🧩 Remove

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `packages` | Select each package included in the confirmed APT removal closure. | `required` | `{"maxItems": 64, "minItems": 1}` |

## 🧩 Purge

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `packages` | Select each package included in the confirmed APT removal closure. | `required` | `{"maxItems": 64, "minItems": 1}` |

## 🧩 Autoremove

| Field | Description | Default | Constraints |
| --- | --- | --- | --- |
| `packages` | Select each package included in the confirmed APT removal closure. | `required` | `{"maxItems": 64, "minItems": 1}` |
