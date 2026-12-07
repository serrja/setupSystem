# Install on Debian

The package supports Debian 13 on amd64 and arm64. Download the [verified loader](https://raw.githubusercontent.com/serrja/setupSystem/main/plugins/debian/packaging/install.sh) and run it as your normal user.

```sh
sh install.sh
```

The loader verifies the stable release package and requests native package installation authorization. The package includes a wheelhouse and one locked Python environment for the host, Linux, Debian and the workstation plugins. Start `setup-system` after the install completes.
