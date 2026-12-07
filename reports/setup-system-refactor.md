# setupSystem refactor report

## Source and workspace

- Repository `serrja/setupSystem` on branch `simplifySetupSystem` at source `777d23c20fdc0baf966d8869529003a1d80d2736`.
- Worktree `/tmp/setup-system-codex.f1lwMvmq/migration`.
- Original checkout was clean on `repairOperationRecovery` at `bc309df4d3b4ec665191e0850286782d412a42aa`. Local `main` was 12 commits behind confirmed GitHub `main`. GitHub API and HTTPS Git agreed on the source SHA.
- The SSH remote probe failed on a local SSH configuration permission check. HTTPS Git and read-only GitHub API provided branch evidence. Git was granted narrowly scoped access to register the linked worktree after its initial write failed on the read-only Git metadata boundary.
- Source prompt SHA-256: `689e14c026b3130faf0d57eac67ea40a9a643abec36fbb07cfb6d2f5ccda727c`.
- The worktree contains 250 modified, 220 removed and 139 new paths before Git rename detection. The migration is available as working-tree changes on the local branch.

## Baseline extension failure

Against the original host and SDK in an isolated profile, `preview_link` tested assets of `deb-v0.7.19` using the host's GitHub origin policy. `git.json` raised `OperationError: No compatible wheel set for cpython 3.14.4 (linux x86_64).` The standalone Git wheel was rejected before download because the old validator required a JSON descriptor. The new connection begins with a wheel and leaves compatibility resolution to uv.

## Implemented scope

The root package and SDK are built as one distribution. The runtime binds installed Python definitions, prepares plans and owns the current asynchronous operation. The UI uses these APIs independently of page lifetime. TOML and environment sources replace saved configuration migrations. A Linux backend owns native authorization and filesystem helpers. The Debian package supplies an offline environment with both providers and the existing workstation extensions.

Removed seven former host subsystems: its database and migrations, operation ledger and persisted history, rollback and recovery, settings upgrade bridge, worker RPC and per-plugin environments, published plugin manifests, and the separately released SDK. Root `docker/` and `mk/` were also removed. System-specific verified file copies used for Plymouth boot changes remain in the boot plugin for explicit administrator inspection.

Public API and configuration examples are in [the implementation walkthrough](../docs/refactor-implementation.md).

## Delivery status

| Stage | Status | Evidence |
| --- | --- | --- |
| Local implementation | AVAILABLE | Root package and SDK, Textual, Linux and Debian providers, 19 plugin definitions, packaging and main-only workflows are in the linked worktree. Acceptance gaps are listed below. |
| Local checks | PASS | See the individual command results and limits below. |
| GitHub CI | NOT RUN | Local workflow validation ran. No run on the migration branch was requested from GitHub. |
| PR | NOT RUN | No branch was pushed or PR created. The target is `main`. |
| Release | NOT RUN | No allocation, attestation or publication was invoked on GitHub for this branch. |
| Remote branches | DEFERRED | Main-only configuration has not been accepted into GitHub `main`. Original observed divergence was `main...dev 1/0`, `main...test 2/0`. Recheck before any deletion. |
| Remote settings | DEFERRED | Read-only branch protection returned HTTP 404 “Branch not protected”. No effective rules were returned and no open PRs were listed. Check permissions and confirm required-check policy when applying the transition. |

## Action preservation matrix

Action IDs below came from the live installed definitions. “Loaded” establishes that the factory and declarations are readable. The checks did not execute each product operation.

| Extension | Current action IDs | Provider, resource and permission boundary |
| --- | --- | --- |
| chatgpt | `install`, `update`, `uninstall`, `check`, `account`, `settings` | Debian package capability for the signed catalog, native manual account handoff. |
| cleanup | `remove`, `purge`, `autoremove` | Debian cleanup capability, protected catalog and explicit package selection, root authorization. |
| codex | `check`, `install`, `update`, `configure`, `login`, `status`, `logout`, `mcp`, `skills`, `uninstall`, `configure-mcp` | Verified official archive in the selected user's executable directory, program config, native terminal and keyring. |
| debian | Provider | Protected APT catalogs, dpkg readback, package and cleanup capabilities, protected privilege recipes. |
| docker | `install`, `update`, `uninstall`, `check`, `setup-mode`, `create-context`, `start-service`, `stop-service`, `login`, `logout`, `prune`, `start-system-service`, `stop-system-service`, `configure`, `remove-owned-contexts` | Docker endpoints, explicit client context and image identity, user session services, Debian package and root service capabilities. |
| foot | `check`, `install`, `update`, `uninstall`, `configure` | User terminal files under the resolved configuration root, Debian package capability. |
| gh | `check`, `status`, `login`, `logout`, `install`, `update`, `uninstall` | Native account sessions and verified selected identities, Debian package capability. |
| git | `check`, `configure`, `generate-key`, `install`, `update`, `uninstall`, `upload-key`, `revoke-key`, `import-identity`, `use-identity`, `remove-owned-keys`, `configure-style`, `verify-ssh`, `remove-local-keys` | Selected repository and user identity files, explicit local key directory and remote key IDs, Debian package capability. |
| greeter | `check`, `install`, `update`, `uninstall`, `activate-login` | Protected display manager files and target, verified account and boot facts, Debian package capability. |
| happ | `check`, `save-subscription`, `import`, `update-subscription`, `remove-subscription`, `export-route`, `reconnect`, `install`, `update`, `uninstall`, `start-system-service`, `stop-system-service`, `forget-local`, `forget-owned-files` | Plugin config and routing files under its app config directory, secret references and Debian packages. |
| hyprland | `check`, `install`, `update`, `uninstall`, `configure`, `save-monitor`, `test-monitor` | User configuration and verified Wayland outputs, Debian package and platform facts. |
| hyprlock | `check`, `install`, `update`, `uninstall`, `configure` | User lock configuration and native session, Debian package capability. |
| linux | Provider | Linux account, filesystem, native terminal and authorization backend. |
| plymouth | `check`, `install`, `update`, `configure` | Protected boot assets and verified copies, boot and Debian package facts, root authorization. |
| python | `check`, `install`, `update`, `configure`, `uninstall`, `remove-tools` | Private current tool environment with reviewed user wrappers, Debian prerequisite packages. |
| regional | `update`, `install`, `timezone`, `locale`, `keyboard` | Protected timezone, locale and keyboard settings, current boot identity, root authorization. |
| snap | `install`, `update`, `uninstall`, `check`, `list-installed`, `start-system-service`, `install-apps`, `update-apps`, `remove-apps`, `check-apps` | Selected applications from the pinned catalog, snapd and Debian platform/packaging, root authorization. |
| waybar | `check`, `install`, `update`, `uninstall`, `configure` | User panel configuration and settings, Debian package capability. |
| zsh | `check`, `install`, `update`, `uninstall`, `configure`, `verify-startup` | User-owned startup blocks and shell history path, Debian package capability. |

The Git action `remove-retired-package` was part of upgrade handling and was removed with that subsystem.

Removal actions based on the former ledger now bind an explicit selection to current fingerprints, versions, or package closure. Existing independently managed files and unexpected edits require manual review.

## Local verification

| Command or observation | Exit | Scope and evidence |
| --- | --- | --- |
| `uv lock --check` | 0 | Current workspace lock resolves 114 packages. |
| `uv run --locked --all-packages pre-commit validate-config .pre-commit.yaml`, `pre-commit install --config .pre-commit.yaml` and `make check` | 0 | Independent temporary Git snapshot exercised the hook installation and all YAML, TOML, whitespace, file-size, Ruff, actionlint, mypy and pytest infrastructure gates. |
| `make build ARTIFACTS=<temporary directory>` | 0 | Built the host, 19 extensions and four support distributions as wheels and sdists. |
| `make check-installed ARTIFACTS=<built distributions> PYTHON=<CPython 3.12.14>` | 0 | Installed the host wheel and hashed runtime dependencies, then ran `--version` and imported the SDK and TCSS resources outside the checkout. |
| `python -m plugins.debian.tooling.catalog`, `plugins/debian/packaging/build.py`, `python -m plugins.debian.tooling.check_package` | 0 | Built the Debian archive and validated the amd64 and arm64 hash inventories. Extracted the archive and installed 70 distributions offline from the amd64 wheelhouse on CPython 3.13.15. The installed host reported `0.7.0.dev0` and loaded the bundled plugin definitions. |
| `ansible-lint --offline <six plugin task files>` | 0 | The production profile accepted the Debian, Greeter, Plymouth, Regional and Snap task files. |
| `uv run --locked --all-packages pytest --collect-only -q` | 5 | No tests were collected. `make infrastructure-check` accepts this expected exit code for the retained infrastructure. |
| One-off SDK and runtime observations in a temporary HOME | 0 | Real child processes covered empty environment, an empty subsequent argument, empty capture, disabled capture, bounded output, timeout, cancellation and callback failure. Runtime loaded all definitions, read Git Help, ran a read-only preview, exercised env/dotenv/TOML precedence, preserved invalid settings until reset, and checked cleanup's no-match, pagination limit and unknown-provider behavior. |
| One-off GitHub CLI account and Snap inventory observations | 0 | An isolated account file returned matching names and `None` for an absent host. A synthetic snapd response exercised the empty inventory parser without accessing the system socket. |
| Confirmed Git `configure-style` in a temporary HOME | 0 | Preview created no file. Starting the plan through `ApplicationAPI` produced `COMPLETE` and wrote the expected files. The next preview reported `NO_CHANGES`. |
| Published Git wheel download via the public HTTPS asset URL | 0 | The downloader accepted the published redirect, saved the wheel and returned a digest that matched the stored bytes. The old wheel served as download evidence. |
| Managed environment connection using the built Cleanup wheel | 0 | The unmarked environment refused connection. The marked environment ran the pinned uv preflight and installation, preserving the installed dependency versions. A new interpreter discovered the Cleanup entry point. |
| Real PTY observation of the Textual CLI | 0 | Mounted the extension page, invoked Add extension by keyboard, dismissed the modal, resized the terminal, sent focus navigation keys and exited. |
| Pinned provider verifier and local receipt serialization | 0 | Rehearsed allocated-version injection, exact wheel/sdist verification and installed smoke in a separate build copy, using public historical allocation data only as a verifier fixture. Receipt construction used synthetic local run/job IDs. |
| `git diff --check` | 0 | Checked tracked edits for patch whitespace errors. Hook checks covered new files as well. |

The initial PTY run timed out at quit while the Add worker was still active. The app now allows exit before package mutation. A subsequent PTY run exited successfully. The first provider verifier run rejected uv's generated `.gitignore` in the artifact directory. `--no-create-gitignore` fixed the artifact set. The first hook run found missing EOF normalization in a Lua template and this report. Both were corrected. A later mypy run caught an unhandled absent output inventory in the Hyprland observer. The observer now reports a partial outcome when it cannot read the inventory.

One Debian rebuild hit the temporary filesystem quota while copying the wheelhouse. Duplicate verification inputs were removed from the temporary workspace before retrying.

## Remaining acceptance

- GitHub CI, the Windows and macOS runtimes, and the actual shared provider allocation, attestation, publication and reuse were not exercised on a hosted runner.
- No real system package install, remove, sudo password entry, desktop session switch, hardware access, or boot change was performed. The Debian package artifact checks use extraction and an isolated Python environment.
- The PTY observation covers startup, Add, Escape, resize, basic focus navigation and quit. It does not cover every Textual form, live session or diagnostic rendering path.
- The arm64 wheelhouse was checked for completeness and hashes. Its binaries were not executed on this amd64 host.
- SDK collection semantics were exercised for application discovery, cleanup and the changed choice boundaries. The filesystem tree snapshot and APT simulation internals still use empty mappings for an empty tree or transaction. This review did not exercise every internal collection boundary.
- Files in the original checkout and user data were preserved. Current implementation and report are in the linked worktree. No external delivery operation was performed.
