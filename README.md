# Pi Terminal for Winc

[简体中文](README.zh-CN.md)

Pi Terminal is a [Winc](https://github.com/DEEIX-AI/Winc) code plugin that sends a file and line reference from the editor to the active [Pi coding agent](https://github.com/earendil-works/pi) terminal. It inserts the reference into the current Pi editor draft and leaves submission to you.

For example, with the cursor on line 247 of `internal/service/standard_display.go`, pressing the shortcut adds:

```text
internal/service/standard_display.go:247
```

Selecting lines 247 through 250 adds `internal/service/standard_display.go:247-250` instead.

## Features

- Works with local macOS workspaces, SSH workspaces on macOS, native Windows workspaces, and WSL workspaces on Windows.
- Sends to the active Pi terminal when one is open, including terminals opened manually.
- Falls back to the dedicated Pi terminal for the current workspace, creating it only when no Pi terminal is running.
- Keeps existing text in the Pi draft and appends the new reference.
- Supports a single cursor line without requiring a selection.
- Optionally copies the original selection to the system clipboard. The setting is off by default.

## Requirements

- Winc `0.4.0` or newer, with the terminal module enabled.
- Pi installed and available on `PATH` in the target environment.
- Python 3 available to the plugin. macOS and WSL also need `pi` on `PATH`; native Windows looks for `pi.cmd` and runs its bundled Node entry point with `node.exe`.
- SSH workspaces need a POSIX remote host with `zsh`, `python3`, and `pi` available after a login shell starts.
- WSL workspaces need `pi` and `python3` inside the selected distribution.

## Install

This is a code plugin. Winc's plugin marketplace currently lists declarative plugins only, so install it from Git:

1. Open **Settings -> Plugins -> Add Plugin -> Install from Git URL**.
2. Enter `https://github.com/YIYMOU/winc-pi-terminal`.
3. Review the declared permissions and enable the plugin.

Winc uses the repository's default branch. On the first SSH launch, the plugin installs `receiver.ts` and `send.py` into `~/.pi/agent/winc-pi/` on the connected remote host. Local and WSL sessions load the receiver directly from the plugin package.

## Usage

| Workspace | Shortcut |
| --- | --- |
| macOS, local or SSH | `Cmd+Option+K` |
| Windows, local or WSL | `Ctrl+Alt+K` |

Place the cursor on a line, or select a range, in a saved workspace file. Press the shortcut. Pi Terminal appends the reference to the active Pi terminal draft and focuses it. Review or extend the prompt in Pi and press Enter when ready.

When several Pi terminals are open, Pi Terminal sends to the active one. If no Pi terminal is open, it opens a dedicated terminal for the current workspace and starts Pi.

The optional **Copy selection to system clipboard** setting copies the raw selected text when a non-empty selection exists. With only a cursor line, it leaves the clipboard unchanged.

## Permissions

Winc asks for approval before enabling a code plugin. Pi Terminal declares:

- File access, because Winc requires an approved directory scope when a code plugin opens a terminal with a local working directory.
- Terminal access, to list the window's running terminals and paste text into the selected Pi terminal.
- Process access for the plugin's Python entry point, `ssh`, `wsl.exe`, `pi`, and the Windows Node entry point used to launch Pi.

The plugin reads editor context through Winc's JSON-RPC API and sends only the relative path and line range to Pi. It does not write to the editor document.

## Current limitations

- A manually opened Pi terminal is recognized by its process name or title. Rename the tab to start with `Pi` if a remote SSH terminal does not expose the remote process name to Winc.
- The Windows and WSL paths are validated with command simulation and a real Pi process on macOS. They still need testing on a physical Windows installation.
- The plugin targets Winc `0.4.0` or newer; older Winc versions do not expose the terminal listing and paste APIs it needs.

## Development

Check and package the plugin with Winc's CLI:

```sh
winc plugin check .
winc plugin pack . -o Pi-Terminal-0.4.0.zip
```

For development, register the folder through **Settings -> Plugins -> Add Plugin -> Load Development Plugin**.

## License

[MIT](LICENSE)

