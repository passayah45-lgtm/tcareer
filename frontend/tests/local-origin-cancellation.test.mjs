import assert from "node:assert/strict";
import {once} from "node:events";
import {createServer, request} from "node:http";
import {test} from "node:test";
import {localOrigin} from "./local-origin.mjs";

test("leaving after sending the request releases the preview upstream", {timeout: 6000}, async () => {
  const backend = createServer();
  backend.listen(0, "127.0.0.1");
  await once(backend, "listening");
  const origin = "http://127.0.0.1:" + backend.address().port;
  const proxy = await localOrigin(origin, origin);
  try {
    const received = once(backend, "request");
    const client = request(proxy.origin + "/api/v1/test", {method:"POST"});
    client.on("error", () => {});
    client.end("demo");
    const [incoming, response] = await received;
    const sent = once(incoming, "end");
    incoming.resume();
    await sent;
    const released = once(response, "close", {signal: AbortSignal.timeout(2000)});
    client.destroy();
    await released;
    backend.once("request", (_, res) => res.end("ready"));
    const next = await fetch(proxy.origin + "/api/v1/test");
    assert.equal(await next.text(), "ready");
  } finally {
    backend.closeAllConnections();
    await proxy.close();
    await new Promise(resolve => backend.close(resolve));
  }
});
