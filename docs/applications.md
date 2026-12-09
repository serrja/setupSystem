# 🧩 Workstation applications

Choose an extension to inspect its settings and supported actions.

## 🧩 Installed extensions

Select a program in the catalog. Its Overview identifies the extension, and Check inspects the program on this machine. Save settings before requesting an action. Preview shows the resolved resources, warnings and required permissions for that action. Settings and input forms use the extension’s Pydantic models.

| Plugin | Actions |
| --- | --- |
| Git | Configure conditional identities, apply an author identity and manage hosting keys. |
| GitHub CLI | Install, update, inspect or remove GitHub CLI using the selected package provider. |
| Docker | Choose daemon mode, manage services and contexts or review one unused image for removal. |
| Codex | Install the official CLI, choose client-supported models and apply configuration per user or project. |
| Happ | Manage named subscription references and export routing rules for native import. |
| Snap | Prepare snapd and check, install, update or remove applications from the administrator-approved catalog. |
| ChatGPT | Install through the selected package provider and its approved signed source. |

## 🧹 User data and removal

Uninstall previews the explicitly selected package names and the APT removal closure. APT changes are refused when the closure includes unselected packages. Review additional packages through the separate cleanup action. Repositories, Docker volumes, vault notes and other personal documents stay under user control.

The program guides describe independent actions and the native steps required by external services. [Git identities](../plugins/git/docs/git_identities.md) · [Happ routing](../plugins/happ/docs/happ_guide.md) · [ChatGPT Desktop](../plugins/chatgpt/docs/chatgpt_guide.md).
