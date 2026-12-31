import assert from "node:assert/strict";
import test from "node:test";
import { getServerApiUrl, proxyTarget } from "../src/lib/server-api-url.mjs";

test("console proxy uses the runtime API origin and preserves the query", () => {
  process.env.API_INTERNAL_URL = "http://api.internal:8000/";
  assert.equal(getServerApiUrl(), "http://api.internal:8000");
  assert.equal(
    proxyTarget("/mem0-api/api/v1/tools", "?q=a%20b&id=1&id=2").href,
    "http://api.internal:8000/api/v1/tools?q=a%20b&id=1&id=2",
  );
  assert.equal(
    proxyTarget("/mem0-api//other.host", "").host,
    "api.internal:8000",
  );
  assert.equal(proxyTarget("/mem0-api-other", ""), null);
});
