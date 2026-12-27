# Changelog

## 0.4.0 - 2026-12-27

- Route references to the active Pi terminal, including manually opened terminals.
- Prefer the active Pi terminal when several are open; create a dedicated terminal only when none is running.
- Require Winc `0.4.0` or newer for the terminal listing and paste APIs.

## 0.3.0 - 2026-12-26

- Add WSL workspace support on Windows.
- Provision the remote Pi receiver automatically on first SSH connection.
- Keep references in the Pi editor draft and leave submission to the user.

## 0.2.0 - 2026-12-26

- Add local macOS and native Windows workspace support.
- Reuse the SSH connection opened for the dedicated Pi terminal on macOS.

## 0.1.0 - 2026-12-26

- Send the current file path and line range from an SSH workspace to a dedicated Pi terminal on macOS.
- Add an optional setting to copy the original editor selection to the clipboard.

