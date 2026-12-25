import assert from "node:assert/strict";
import test from "node:test";
import config from "../next.config.mjs";

test("tool requests use the same private API origin as the dashboard", async () => {
  process.env.API_INTERNAL_URL = "http://backend:8000";
  const rules = await config.rewrites();
  const proxy = rules.find((rule) => rule.source === "/mem0-api/:path*");
  assert.equal(proxy.destination, "http://backend:8000/:path*");
});
