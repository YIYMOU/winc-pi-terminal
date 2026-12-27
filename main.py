"""Winc JSON-RPC client for a dedicated Pi terminal."""

import collections
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time


WINDOWS = sys.platform == "win32"
SSH = "ssh.exe" if WINDOWS else "/usr/bin/ssh"
RECEIVER = Path(__file__).resolve().parent / "remote" / "receiver.ts"
WSL_PREFIX = "wsl="
SSH_OPTIONS = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "ConnectTimeout=5"]


class Winc:
    def __init__(self):
        self.sequence = 0
        self.actions = collections.deque()
        self.settings = {}
        self.workspace = None
        self.folders = []
        self.terminals = {}
        self.endpoints = tempfile.TemporaryDirectory(prefix="winc-pi-", dir=None if WINDOWS else "/tmp")
        self.remote_ready = set()

    def write(self, method, params, request_id=None):
        message = {"jsonrpc": "2.0", "method": method, "params": params}
        if request_id is not None:
            message["id"] = request_id
        body = json.dumps(message, ensure_ascii=False).encode()
        sys.stdout.buffer.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        sys.stdout.buffer.flush()

    def read(self):
        length = None
        while True:
            header = sys.stdin.buffer.readline()
            if not header:
                raise EOFError
            if header in (b"\r\n", b"\n"):
                break
            name, value = header.split(b":", 1)
            if name.lower() == b"content-length":
                length = int(value)
        if length is None or not 0 < length <= 32 * 1024 * 1024:
            raise ValueError("无效的 Winc 消息长度。")
        body = sys.stdin.buffer.read(length)
        if len(body) != length:
            raise EOFError
        return json.loads(body)

    def event(self, message):
        method = message.get("method")
        params = message.get("params") or {}
        if method in ("winc/initialize", "winc/settingsChanged"):
            self.settings = params.get("settings", {})
        if method == "winc/initialize":
            self.workspace = params.get("workspace")
            self.folders = params.get("folders") or []
        elif method == "winc/workspaceChanged":
            self.workspace = params
        elif method == "winc/foldersChanged":
            self.folders = params.get("folders") or []
        elif method == "winc/terminalExited":
            for key, terminal in tuple(self.terminals.items()):
                if terminal[0] != params.get("id"):
                    continue
                self.endpoint(terminal[1]).unlink(missing_ok=True)
                del self.terminals[key]
        elif method == "winc/action" and params.get("action") == "send":
            self.actions.append(params.get("context") or {})
        elif method == "winc/exit":
            raise EOFError

    def request(self, method, params):
        self.sequence += 1
        request_id = self.sequence
        self.write(method, params, request_id)
        while True:
            reply = self.read()
            if reply.get("id") == request_id and "method" not in reply:
                if "error" in reply:
                    raise RuntimeError(reply["error"]["message"])
                return reply.get("result")
            self.event(reply)

    def reference(self, context, editor):
        remote = context.get("remote")
        local = context.get("path")
        if (context.get("target") != "editor" or not (remote or local)
                or editor.get("remote") != remote or editor.get("path") != local):
            raise ValueError("请将编辑光标放在工作区的文件中。")
        selections = editor.get("selections") or []
        if not selections:
            raise ValueError("无法获取当前文件的编辑光标位置。")
        host = remote["host"] if remote else None
        if host and host.startswith(WSL_PREFIX):
            distro = host.removeprefix(WSL_PREFIX)
            if not WINDOWS or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", distro):
                raise ValueError("此工作区的 WSL 发行版无效，或 Winc 没有运行在 Windows 上。")
        elif host and (not re.fullmatch(r"[A-Za-z0-9_@.:-]+", host) or host.startswith("-")):
            raise ValueError("此 SSH 目标无法作为 OpenSSH 主机名使用。")
        filename = PurePosixPath(remote["path"]) if remote else Path(local)
        roots = []
        for folder in (self.workspace, *self.folders):
            folder = folder or {}
            if remote:
                location = folder.get("remote") or {}
                path = location.get("path") if location.get("host") == host else None
            else:
                path = folder.get("path")
            if path:
                root = PurePosixPath(path) if remote else Path(path)
                if filename.is_relative_to(root):
                    roots.append(root)
        if not roots:
            raise ValueError("当前文件不在已打开的工作区目录内。")
        root = max(roots, key=lambda path: len(path.parts))
        selection = selections[0]
        start, end = selection["start"], selection["end"]
        last = end["line"] - int(end["column"] == 1 and end["line"] > start["line"])
        lines = str(start["line"]) if start["line"] == last else f'{start["line"]}-{last}'
        path = filename.relative_to(root).as_posix()
        if any(ord(char) < 32 or ord(char) == 127 for char in path):
            raise ValueError("文件路径包含控制字符，无法插入 Pi 草稿。")
        return (host, str(root)), f"{path}:{lines}", selection

    def open_terminal(self, key):
        host, root = key
        token = secrets.token_hex(16)
        if host and host.startswith(WSL_PREFIX):
            if not RECEIVER.is_file():
                raise RuntimeError("Pi Terminal 插件缺少 WSL 接收扩展。")
            startup = (
                'WINC_PI_RECEIVER=$(wslpath -a -u "$2") || exit; '
                'export WINC_PI_RECEIVER WINC_PI_ROOT="$1" WINC_PI_TOKEN="$3"; '
                'exec /bin/bash -lic \'cd "$WINC_PI_ROOT" && exec pi -e "$WINC_PI_RECEIVER"\''
            )
            params = {
                "argv": [*wsl_command(host), "/bin/sh", "-c", startup,
                         "winc-pi", root, str(RECEIVER), token],
                "cwd": {"path": str(Path.home())},
                "env": {"WSL_UTF8": "1"},
            }
        elif host:
            self.provision_ssh(host)
            remote_command = (
                f"cd {shlex.quote(root)} && export WINC_PI_TOKEN={token} && "
                'exec zsh -lic \'exec pi -e "$HOME/.pi/agent/winc-pi/receiver.ts"\''
            )
            argv = ["ssh", "-tt", *SSH_OPTIONS]
            if not WINDOWS:
                argv += ["-M", "-S", str(self.endpoint(token)), "-o", "ControlPersist=no"]
            params = {"argv": [*argv, "--", host, remote_command],
                      "cwd": {"path": str(Path.home())}}
        else:
            if not RECEIVER.is_file():
                raise RuntimeError("Pi Terminal 插件缺少本地接收扩展。")
            params = {
                "argv": [*local_pi_command(), "-e", str(RECEIVER)],
                "cwd": {"path": root},
                "env": {"WINC_PI_TOKEN": token, "WINC_PI_LOCAL_ENDPOINT": str(self.endpoint(token))},
            }
        folder = PurePosixPath(root) if host else Path(root)
        result = self.request("winc/openTerminal", {
            **params, "title": "Pi · " + folder.name, "show": True,
        })
        terminal = (result["id"], token)
        self.terminals[key] = terminal
        return terminal

    def endpoint(self, token):
        return Path(self.endpoints.name, token)

    def provision_ssh(self, host):
        if host in self.remote_ready:
            return
        payload = {
            name: RECEIVER.with_name(name).read_text(encoding="utf-8")
            for name in ("receiver.ts", "send.py")
        }
        script = """import json, os, pathlib, sys
directory = pathlib.Path(os.environ["HOME"]) / ".pi" / "agent" / "winc-pi"
directory.mkdir(mode=0o700, parents=True, exist_ok=True)
for name, contents in json.load(sys.stdin).items():
    target = directory / name
    if target.is_symlink():
        raise OSError(f"refusing symlink: {target}")
    if not target.exists() or target.read_text(encoding="utf-8") != contents:
        target.write_text(contents, encoding="utf-8")
    target.chmod(0o600)
"""
        reply = subprocess.run(
            [SSH, "-T", *SSH_OPTIONS, "--", host, "python3 -c " + shlex.quote(script)],
            input=json.dumps(payload), text=True, encoding="utf-8", errors="replace",
            capture_output=True, timeout=24,
        )
        if reply.returncode:
            error = reply.stderr.strip().splitlines()
            raise RuntimeError(error[-1] if error else "无法在 SSH 主机安装 Pi 接收扩展。")
        self.remote_ready.add(host)

    def send_reference(self, host, token, reference):
        if host is None:
            endpoint = self.endpoint(token)
            deadline = time.monotonic() + 16
            while not endpoint.is_file():
                if time.monotonic() >= deadline:
                    raise RuntimeError("本地 Pi 草稿入口未就绪，请检查专用卡片。")
                time.sleep(0.025)
            port = int(endpoint.read_text(encoding="ascii"))
            with socket.create_connection(("127.0.0.1", port), timeout=3) as client:
                client.sendall(f"{token}\n{reference}".encode())
                client.shutdown(socket.SHUT_WR)
                with client.makefile("rb") as response:
                    if response.readline(32) != b"ok\n":
                        raise RuntimeError("本地 Pi 未确认写入草稿。")
            return
        options = {}
        if host.startswith(WSL_PREFIX):
            sender = 'script=$(wslpath -a -u "$1") || exit; exec python3 "$script" "$2"'
            argv = [*wsl_command(host), "/bin/sh", "-c", sender,
                    "winc-pi", str(RECEIVER.with_name("send.py")), token]
            options = {"env": {**os.environ, "WSL_UTF8": "1"},
                       "creationflags": subprocess.CREATE_NO_WINDOW}
        else:
            argv = [SSH, "-T", *SSH_OPTIONS]
            if not WINDOWS:
                socket_path = self.endpoint(token)
                deadline = time.monotonic() + 6
                while not socket_path.is_socket():
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Pi 专用卡片的 SSH 连接未就绪，请检查终端后重试。")
                    time.sleep(0.025)
                # A closed card must not cause OpenSSH to open a second connection.
                argv += ["-S", str(socket_path), "-o", "ProxyCommand=/usr/bin/false"]
            argv += ["--", host, f'python3 "$HOME/.pi/agent/winc-pi/send.py" {token}']
        reply = subprocess.run(
            argv, input=reference, text=True, encoding="utf-8",
            errors="replace", capture_output=True, timeout=24, **options,
        )
        if reply.returncode:
            error = reply.stderr.strip().splitlines()
            raise RuntimeError(error[-1] if error else "无法连接 Pi 草稿接收入口。")

    def send_selection(self, context):
        copy = self.settings.get("copy-selection", False)
        editor = self.request("winc/getEditor", {"text": copy}) or {}
        key, reference, selection = self.reference(context, editor)
        terminals = (self.request("winc/listTerminals", {}) or {}).get("terminals", [])
        preferred_ids = []
        own_terminal = self.terminals.get(key)
        if own_terminal is not None:
            preferred_ids.append(own_terminal[0])
        preferred_ids.extend(
            item[0] for item in reversed(self.terminals.values())
            if item[0] not in preferred_ids
        )
        target = select_pi_terminal(terminals, preferred_ids)
        if copy and selection["start"] != selection["end"]:
            text = editor["text"]
            start = editor_offset(text, selection["start"])
            end = editor_offset(text, selection["end"])
            copy_to_clipboard(text[start:end])
        if target is not None:
            self.request("winc/pasteTerminalText", {
                "tab": target["tab"], "text": reference, "show": True,
            })
            return
        terminal = self.terminals.get(key)
        if terminal is None:
            terminal = self.open_terminal(key)
        else:
            self.request("winc/showTerminal", {"id": terminal[0]})
        self.send_reference(key[0], terminal[1], reference)

    def run(self):
        while True:
            if not self.actions:
                self.event(self.read())
                continue
            try:
                self.send_selection(self.actions.popleft())
            except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
                self.write("winc/notify", {"message": str(error), "level": "error"})


def editor_offset(text, point):
    offset = 0
    for _ in range(point["line"] - 1):
        offset = text.index("\n", offset) + 1
    return offset + point["column"] - 1


def is_pi_terminal(terminal):
    if "id" in terminal:
        return True
    process = terminal.get("process")
    if isinstance(process, str):
        name = process.replace("\\", "/").rsplit("/", 1)[-1].casefold()
        if name in ("pi", "pi.exe"):
            return True
    title = terminal.get("title")
    if isinstance(title, str):
        return bool(re.match(r"^(?:pi|π)(?=$|[\s·:|\-])", title.strip(), re.IGNORECASE))
    return False


def select_pi_terminal(terminals, preferred_ids):
    candidates = [terminal for terminal in terminals if is_pi_terminal(terminal)]
    for terminal in candidates:
        if terminal.get("active"):
            return terminal
    if len(candidates) == 1:
        return candidates[0]
    for preferred_id in preferred_ids:
        for terminal in candidates:
            if terminal.get("id") == preferred_id:
                return terminal
    return candidates[0] if candidates else None


def wsl_command(host):
    return ["wsl.exe", "-d", host.removeprefix(WSL_PREFIX), "--exec"]


def local_pi_command():
    if not WINDOWS:
        return ["pi"]
    npm_shim = shutil.which("pi.cmd")
    if not npm_shim:
        raise RuntimeError("未找到 pi.cmd，请先安装 Pi，并将 npm 的命令目录加入 PATH。")
    # Launch the npm package's Node entry point directly from the terminal on Windows.
    modules = Path(npm_shim).parent / "node_modules"
    for scope in ("@earendil-works", "@mariozechner"):
        package = modules / scope / "pi-coding-agent"
        manifest = package / "package.json"
        if manifest.is_file():
            bin_entry = json.loads(manifest.read_text(encoding="utf-8"))["bin"]
            entry = package / (bin_entry["pi"] if isinstance(bin_entry, dict) else bin_entry)
            if entry.is_file():
                return ["node.exe", str(entry)]
    raise RuntimeError("找到了 pi.cmd，但未找到 Pi 的 npm 包入口。")


def copy_to_clipboard(text):
    command = ["/usr/bin/pbcopy"]
    if WINDOWS:
        command = [
            "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
            "[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false); "
            "Set-Clipboard -Value ([Console]::In.ReadToEnd())",
        ]
    subprocess.run(command, input=text.encode(), check=True)


if __name__ == "__main__":
    winc = Winc()
    try:
        winc.run()
    except EOFError:
        pass
    finally:
        winc.endpoints.cleanup()
