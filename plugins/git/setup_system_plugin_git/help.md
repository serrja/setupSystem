# 🧩 Git

Git workstation plugin.

## ⚙️ Author identities

Choose Configure author identity, enter an author and an existing directory, then review both paths. Git reads the identity fragment for repositories below that directory. A local repository setting can override it. The signing field accepts a full OpenPGP fingerprint. Check the effective identity inside a checkout with `git config --show-origin --get user.email`. [Git configuration](https://git-scm.com/docs/git-config).

## 📦 Native client and hosting

Install sets up Git and OpenSSH. Use the separate GitHub CLI plugin to install gh and manage hosting sign-in. Remote key actions use the selected hosting account after explicit confirmation.

## 🔐 SSH keys

Choose the OpenSSH public key and hosting account for Upload public SSH key. The result records its server ID and fingerprint. Verify SSH account access uses the chosen public key, strict known-host checking and noninteractive OpenSSH. Unlock the key in your agent first. Revoke SSH key checks the reviewed ID and fingerprint before sending a deletion to the hosting service. [GitHub SSH connection test](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/testing-your-ssh-connection).


Create an SSH key opens Debian's root-owned GNOME OpenSSH passphrase dialog when a graphical session and `ssh-askpass-gnome` are available. OpenSSH writes an encrypted Ed25519 pair into a dedicated directory under `~/.ssh/setup-system` and returns its public fingerprint. Choose Upload public SSH key separately. In a terminal-only session, run `ssh-keygen -t ed25519`, choose an unused filename, enter the passphrase in OpenSSH and select the resulting public file for upload. A terminal-created identity remains user-owned. [OpenSSH key generation](https://man.openbsd.org/ssh-keygen) · [Debian GNOME OpenSSH prompt](https://packages.debian.org/trixie/ssh-askpass-gnome).

Remote and local removal actions use explicit selections. Review the displayed account, key ID, fingerprint and local paths. Inspect the remaining files or keys if a removal stops partway through.

Preview names the private staging directory, `~/.ssh/setup-system/.generate-<key-name>`. If generation stops before publication, select the same key name to display the exact recovery path. The files there may be incomplete, and a rejected empty passphrase can leave an unencrypted private key. Keep the directory private. Check its owner and permissions and use `ssh-keygen -lf` on its public file to inspect the fingerprint. Move the entire staged directory to a private location you control before retrying. Review its contents yourself before any deletion. The manager leaves interrupted and unrecognized files in place.
