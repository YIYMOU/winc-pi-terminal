import { chmodSync, lstatSync, mkdirSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import { createServer, type Server } from "node:net";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function (pi: ExtensionAPI) {
  const token = process.env.WINC_PI_TOKEN ?? "";
  if (!/^[a-f0-9]{32}$/.test(token)) return;

  const localEndpoint = process.env.WINC_PI_LOCAL_ENDPOINT;
  const uid = process.getuid?.();
  const directory = "/tmp/winc-pi-" + uid;
  const endpoint = localEndpoint || join(directory, token + ".sock");
  let server: Server | undefined;

  pi.on("session_start", (_event, ctx) => {
    if (server || !ctx.hasUI) return;
    if (!localEndpoint) {
      mkdirSync(directory, { mode: 0o700, recursive: true });
      const info = lstatSync(directory);
      if (!info.isDirectory() || info.uid !== uid || (info.mode & 0o077) !== 0) {
        throw new Error("Pi 的 Winc 草稿目录权限无效");
      }
    }
    server = createServer({ allowHalfOpen: true }, (connection) => {
      const chunks: Buffer[] = [];
      let size = 0;
      connection.setTimeout(3000, () => connection.destroy());
      connection.on("error", () => connection.destroy());
      connection.on("data", (chunk: Buffer) => {
        size += chunk.length;
        if (size > 8192 + (localEndpoint ? token.length + 1 : 0)) connection.destroy();
        else chunks.push(chunk);
      });
      connection.on("end", () => {
        const payload = Buffer.concat(chunks).toString("utf8");
        if (localEndpoint && !payload.startsWith(token + "\n")) {
          connection.end("invalid\n");
          return;
        }
        const reference = localEndpoint ? payload.slice(token.length + 1) : payload;
        if (!reference || /[\p{Cc}]/u.test(reference)) {
          connection.end("invalid\n");
          return;
        }
        try {
          const draft = ctx.ui.getEditorText();
          const separator = draft && !/\s$/.test(draft) ? "\n" : "";
          ctx.ui.pasteToEditor(separator + reference);
          connection.end("ok\n");
        } catch {
          connection.end("failed\n");
        }
      });
    });
    server.on("error", (error) => ctx.ui.notify("Winc 草稿入口：" + error.message, "error"));
    if (localEndpoint) {
      const listener = server;
      listener.listen(0, "127.0.0.1", () => {
        const address = listener.address();
        if (!address || typeof address === "string") return;
        try {
          const pending = endpoint + ".tmp";
          writeFileSync(pending, String(address.port), { mode: 0o600 });
          renameSync(pending, endpoint);
        } catch (error) {
          listener.close();
          ctx.ui.notify("Winc 草稿入口：" + String(error), "error");
        }
      });
    } else {
      server.listen(endpoint, () => chmodSync(endpoint, 0o600));
    }
  });

  pi.on("session_shutdown", () => {
    if (!server) return;
    server.close();
    server = undefined;
    try {
      unlinkSync(endpoint);
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
    }
  });
}
