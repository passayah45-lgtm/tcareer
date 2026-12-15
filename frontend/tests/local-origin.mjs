import {Agent, createServer, request} from "node:http";
import {once} from "node:events";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";

export function previewOrigin(fallback) {
  const url = new URL(process.env.TEST_LOCAL_ORIGIN || fallback);
  assert.ok(url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname),
    "Preview tests may use loopback services only");
  return url.origin;
}

// Keep Set-Cookie headers separate and let Chrome (not Playwright) own the cookie jar.
export async function localOrigin(frontend, django, traceCookies = false, port = 0) {
  for (const url of [frontend, django]) {
    const target = new URL(url);
    assert.ok(target.protocol === "http:" && ["localhost", "127.0.0.1"].includes(target.hostname));
  }
  const versions = new Map();
  const version = value => {
    if (!value) return 0;
    const key = createHash("sha256").update(value).digest("hex");
    if (!versions.has(key)) versions.set(key, versions.size + 1);
    return versions.get(key);
  };
  // Keep concurrent tabs within the disposable Django live server's small listen backlog.
  const apiAgent = new Agent({keepAlive: true, maxSockets: 4});
  const server = createServer((req, res) => {
    const api = req.url.startsWith("/api/v1/");
    const target = new URL(api ? django : frontend);
    const upstream = request({hostname: target.hostname, family: 4, port: target.port, path: req.url,
      agent: api ? apiAgent : undefined, method: req.method, headers: {...req.headers, connection: api ? "keep-alive" : "close"}}, reply => {
      if (traceCookies && req.url.startsWith("/api/v1/auth/")) {
        const sent = /(?:^|; )tcareer_refresh=([^;]+)/.exec(req.headers.cookie || "")?.[1];
        const issued = /^tcareer_refresh=([^;]+)/.exec(reply.headers["set-cookie"]?.find(c => c.startsWith("tcareer_refresh=")) || "")?.[1];
        console.info("Local auth", req.url.split("?")[0], reply.statusCode, "cookie versions", version(sent), version(issued));
      }
      res.writeHead(reply.statusCode, reply.headers);
      reply.pipe(res);
    });
    upstream.on("error", error => {
      if (res.destroyed) return;
      console.warn("Loopback test upstream", req.method, req.url.startsWith("/api/v1/auth/") ? req.url.split("?")[0] : api ? "api" : "next", error.code, "reused:", upstream.reusedSocket);
      if (res.headersSent) res.destroy();
      else { res.writeHead(502); res.end(); }
    });
    // 'aborted' only covers an incomplete incoming request. The browser can also
    // leave after the upload is complete, while waiting for the API response.
    res.once("close", () => { if (!res.writableFinished) upstream.destroy(); });
    if (api) upstream.setTimeout(25000, () => upstream.destroy(new Error("Loopback API idle timeout")));
    req.once("aborted", () => upstream.destroy());
    req.pipe(upstream);
  });
  server.listen(port, "127.0.0.1");
  await once(server, "listening");
  return {server, origin: "http://127.0.0.1:" + server.address().port, close: async () => {
    const stopped = once(server, "close");
    server.close(); server.closeAllConnections(); apiAgent.destroy(); await stopped;
  }};
}
