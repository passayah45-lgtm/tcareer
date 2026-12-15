import { test } from "node:test";
import assert from "node:assert/strict";
import { mediaOrigins } from "./media-origins.mjs";

test("hosted classroom excludes every QA origin and rejects ambiguous origins", () => {
  const env = {TCAREER_FREE_PILOT:"1", PILOT_ORIGIN:"https://www.example.test"};
  assert.deepEqual([...mediaOrigins(env)], [env.PILOT_ORIGIN]);
  for (const PILOT_ORIGIN of ["*", "https://*.example.test", "https://www.example.test/path",
    "http://www.example.test", "https://user@www.example.test"]) {
    assert.throws(() => mediaOrigins({...env, PILOT_ORIGIN}));
  }
  assert.throws(() => mediaOrigins({...env, TCAREER_ACADEMIC_REVIEW:"1"}));
});

test("the local media default does not authorize either acceptance origin", () => {
  assert.deepEqual([...mediaOrigins({})], ["http://localhost:3457"]);
  assert.deepEqual([...mediaOrigins({TCAREER_ACADEMIC_REVIEW:"*"})], ["http://localhost:3457"]);
});
test("academic acceptance retains the configured origins and trusts no aliases", () => {
  const origins = mediaOrigins({TCAREER_WORKSPACE_REVIEW:"1", TCAREER_ACADEMIC_REVIEW:"1"});
  assert.deepEqual([...origins], ["http://localhost:3457","http://localhost:3467","http://localhost:3481"]);
  for (const other of ["null", "http://localhost:3482", "https://localhost:3481", "http://127.0.0.1:3481", "http://localhost.example.test:3481", "*"])
    assert.equal(origins.has(other), false);
});
