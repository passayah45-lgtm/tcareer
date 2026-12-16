// Manual, loopback-only failure preview. No credentials, upstream API or database access.
const {createServer} = require("node:http");
const {resolve} = require("node:path");
const dir = resolve(__dirname, "../../frontend");
const next = require(require.resolve("next", {paths:[dir]}));
const listen = (server, port) => new Promise((ok, fail) => {
  server.once("error", fail);
  server.listen(port, "127.0.0.1", ok);
});

async function main() {
  const configured = process.env.TCAREER_PREVIEW_APP_ORIGIN || process.env.FRONTEND_URL;
  if (!configured) throw new Error("missing preview origin");
  const appUrl = new URL(configured);
  if (!["http:", "https:"].includes(appUrl.protocol) ||
      !["localhost", "127.0.0.1", "[::1]"].includes(appUrl.hostname) ||
      ["3426", "3427"].includes(appUrl.port) || appUrl.username || appUrl.password ||
      appUrl.pathname !== "/" || appUrl.search || appUrl.hash) throw new Error("invalid preview origin");
  process.env.TCAREER_PREVIEW_APP_ORIGIN = appUrl.origin;
  process.env.INTERNAL_API_URL = "http://127.0.0.1:3427/api/v1";
  process.env.NODE_ENV = "production";
  const faults = createServer((req, res) => {
    const url = new URL(req.url, "http://127.0.0.1");
    const scenario = url.searchParams.get("search") || url.pathname.split("/").filter(Boolean).at(-1);
    res.setHeader("Cache-Control", "no-store");
    if (scenario === "DEMO-NETWORK") return res.destroy();
    if (scenario === "DEMO-MALFORMED") {
      res.writeHead(200, {"Content-Type":"application/json"});
      return res.end('{"success":true,"data":{}}');
    }
    res.writeHead(503, {"Content-Type":"application/json"});
    res.end('{"success":false,"data":null}');
  });
  await listen(faults, 3427);
  const app = next({dev:false, dir, hostname:"127.0.0.1", port:3426});
  await app.prepare();
  const handler = app.getRequestHandler();
  const server = createServer((req,res) => {
    const path = new URL(req.url,"http://127.0.0.1").pathname;
    if (req.method === "GET" && path === "/") {
      res.writeHead(307, {Location: appUrl.origin + "/", "Cache-Control": "no-store"});
      return res.end();
    }
    if (req.method !== "GET" || !/^\/(?:verify|courses|_next)(?:\/|$)/.test(path)) {
      res.writeHead(404); return res.end();
    }
    return handler(req,res);
  });
  await listen(server, 3426);
  console.log("Stage 4A local failure preview ready at http://127.0.0.1:3426");
}
main().catch(() => { console.error("Could not start the failure preview. Set TCAREER_PREVIEW_APP_ORIGIN to the normal local app origin and check the build and preview ports."); process.exit(1); });
