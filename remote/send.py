"""Send a Winc file reference to the Pi instance for one terminal."""

import os
from pathlib import Path
import re
import socket
import sys
import time


def main():
    token = sys.argv[1]
    reference = sys.stdin.buffer.read(8193)
    if not re.fullmatch("[a-f0-9]{32}", token) or not 0 < len(reference) <= 8192:
        raise SystemExit("Pi 引用或会话标识无效。")
    address = Path("/tmp", f"winc-pi-{os.getuid()}", token + ".sock")
    deadline = time.monotonic() + 16
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(3)
        while True:
            try:
                client.connect(str(address))
                break
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic() >= deadline:
                    raise SystemExit("Pi 草稿尚未就绪。请检查专用卡片，再按一次快捷键。")
                time.sleep(0.15)
        client.sendall(reference)
        client.shutdown(socket.SHUT_WR)
        with client.makefile("rb") as response:
            if response.readline(32) != b"ok\n":
                raise SystemExit("Pi 未确认写入草稿。")


if __name__ == "__main__":
    main()
