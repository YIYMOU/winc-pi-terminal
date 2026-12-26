# Pi Terminal for Winc

[English](README.md)

Pi Terminal 是一个 [Winc](https://github.com/DEEIX-AI/Winc) 代码插件。它把编辑器中的文件相对路径和行号发送到专用的 [Pi coding agent](https://github.com/earendil-works/pi) 终端，插入 Pi 当前的输入草稿，由你确认后按 Enter 提交。

例如，光标停在 `internal/service/standard_display.go` 第 247 行时，按快捷键会向 Pi 草稿追加：

```text
internal/service/standard_display.go:247
```

如果选中第 247 到 250 行，则发送 `internal/service/standard_display.go:247-250`。

## 功能

- 支持 macOS 本地工作区、macOS 上的 SSH 工作区、Windows 原生工作区和 Windows 上的 WSL 工作区。
- 每个工作区复用插件创建的专用 Pi 终端及其连接。
- 保留 Pi 草稿里已有的文字，把新引用追加到草稿末尾。
- 只停留光标、不选中文字时，发送光标所在行。
- 可选把原始选区复制到系统剪贴板，默认关闭。

## 环境要求

- Winc `0.3.1031-nightly.6` 或更新版本，并启用终端模块。
- 目标环境中已安装 Pi，且 `PATH` 可以找到它。
- 插件运行需要 Python 3。macOS 和 WSL 需要 `pi` 在 `PATH` 中；Windows 原生环境会查找 `pi.cmd`，并通过 `node.exe` 启动它的 Node 入口。
- SSH 远端需要 POSIX 环境，登录 shell 启动后能找到 `zsh`、`python3` 和 `pi`。
- WSL 发行版内需要能找到 `pi` 和 `python3`。

## 安装

这是代码插件，目前 Winc 插件市场的浏览列表只支持声明式插件，因此请从 Git 安装：

1. 打开 **设置 → 插件 → 添加插件 → 从 Git 地址安装**。
2. 输入 `https://github.com/YIYMOU/winc-pi-terminal`。
3. 查看权限说明并启用插件。

Winc 会使用仓库的默认分支。首次启动 SSH 终端时，插件会把 `receiver.ts` 和 `send.py` 安装到远端主机的 `~/.pi/agent/winc-pi/`。本地和 WSL 会话直接从插件包加载接收扩展。

## 使用

| 工作区 | 快捷键 |
| --- | --- |
| macOS 本地或 SSH | `Cmd+Option+K` |
| Windows 本地或 WSL | `Ctrl+Alt+K` |

在工作区文件中放置光标，或选中一段代码，然后按快捷键。Pi Terminal 会聚焦该工作区对应的专用终端，并把引用追加到当前 Pi 草稿。在 Pi 中检查或补充问题，准备好后按 Enter。

第一次按快捷键会打开专用终端并启动 Pi，之后复用这个终端。如果该终端已关闭，下次按键会重新创建。

开启 **同时复制到系统剪贴板** 后，只有存在非空选区时才会把原始选中的文本复制到剪贴板。仅有光标时不会改动剪贴板。

## 权限说明

Winc 在启用代码插件前会请求确认。Pi Terminal 声明了：

- 文件访问权限：Winc 要求代码插件以本地目录作为终端工作目录时具备已批准的目录范围。
- 启动 Python 入口、`ssh`、`wsl.exe`、`pi`，以及 Windows 上启动 Pi 的 Node 入口的进程权限。

插件通过 Winc 的 JSON-RPC 接口读取编辑器上下文，只把相对路径和行号发送给 Pi，不会修改编辑器中的文档。

## 当前限制

- 每个工作区使用插件自己创建的 Pi 专用终端。当前 Winc 插件 API 还不能把引用发送到任意一个已经手动打开的 Pi 终端。
- 插件按工作区保存专用终端，暂不支持在多个手动选中的 Pi 终端之间路由。
- Windows 和 WSL 路径已通过命令模拟和 macOS 上的真实 Pi 进程验证，仍需要在真实 Windows 环境中实测。
- 插件面向 Winc `0.3.1031-nightly.6` 及更新版本；旧版 Winc 没有它需要的终端接口。

## 开发

使用 Winc CLI 检查和打包：

```sh
winc plugin check .
winc plugin pack . -o Pi-Terminal-0.3.0.zip
```

开发时可以通过 **设置 → 插件 → 添加插件 → 加载开发插件** 直接加载这个目录。

## 许可证

[MIT](LICENSE)
