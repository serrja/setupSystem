# 🖥️ Terminal and shell

Press **Super+Enter** in the managed Hyprland session to open Foot with the desktop palette and fonts. [Desktop theme](../../hyprland/docs/theme.md) · [Fonts](../../hyprland/docs/fonts.md)

## 🐚 Configure Zsh

On the **Zsh** card, preview **Configure** to review changes to an existing Zsh installation. Apply checks startup in an isolated home and writes only the reviewed user files. It preserves existing text outside the managed blocks and keeps the account's login shell. An existing `HISTFILE` takes precedence, followed by an existing `~/.zsh_history`. A new profile otherwise uses `$XDG_STATE_HOME/zsh/history`.

If startup fails, use `zsh -f` or the previous shell to inspect the files. Review any changed shell startup files against your expected configuration.
