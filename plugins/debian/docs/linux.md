# Debian native operations

The Debian package installs the runtime under `/var/lib/setup-system/python`. Its protected
launcher and platform probe are console entry points from the pinned offline wheelhouse.
The launcher accepts reviewed typed requests and uses sudo for a fixed set of root modules.
The password comes from the current user's authorization prompt through the controlling terminal.
The reviewed request travels on a separate standard input stream.

Provision a root-owned regular file at `/etc/setup-system/runtime.env` before using the native
helpers. The directory and file must be readable by the invoking account and writable only by
root. Copy the relevant process and download settings from the source distribution's dotenv
example. For Snap application operations, supply the approved catalog and Snap settings in the
protected profile as well. Choose and configure the user's dotenv file separately. Set
`SETUP_SYSTEM_PACKAGE_UV_EXECUTABLE` to an approved absolute uv executable. The packaged uv
is available at `/usr/lib/setup-system/runtime/uv/<architecture>/uv`.

APT uses the protected `/etc/apt/sources.list.d/debian.sources` configuration. Use HTTPS
`deb` stanzas with `URIs`, `Suites`, `Components`, and `Signed-By` fields. Provide the Debian
suites your operations require, including backports if applicable. `Signed-By` identifies an
absolute protected keyring. The backend builds private indexes, pins the reviewed versions and
checks the archive digests before dpkg can apply changes.

For ChatGPT, an administrator must approve the package vendor and provide
`/etc/setup-system/apt/chatgpt.sources` with its approved signing key. An absent or invalid source
blocks Preview. GitHub CLI uses the selected Debian sources.

Verify hardware, graphical login and boot changes on a separately authorized disposable target.
