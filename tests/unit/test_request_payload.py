"""HTTP log preview tests. No live credentials or database required."""

import json
from unittest import TestCase

from personainsight.api.request_payload import (
    MAX_BYTES,
    MAX_CHARS,
    Capture,
    eligible,
    preview,
)
from starlette.requests import Request


def request(path, query=b""):
    return Request(
        {
            "type": "http",
            "path": path,
            "query_string": query,
            "headers": [
                (b"content-type", b"application/json"),
                (b"authorization", b"not-for-logs"),
            ],
        }
    )


class TestPayload(TestCase):
    def test_exclusions(self):
        for path in [
            "/auth/login",
            "/api-keys",
            "/configure",
            "/requests",
            "/site/console/profile-policy",
            "/agent/steps",
        ]:
            self.assertFalse(eligible(request(path)))
        for view in (b"requests", b"messages"):
            self.assertFalse(
                eligible(request("/site/console/records", b"view=" + view))
            )
        self.assertTrue(eligible(request("/site/console/records", b"view=facts")))

    def test_chunks_and_credentials(self):
        capture = Capture()
        for body in (b'{"query":"hello",', b'"metadata":{"apiKey":"sensitive"}}'):
            capture.receive({"type": "http.request", "body": body})
        capture.send(
            {
                "type": "http.response.start",
                "headers": [(b"content-type", b"application/json")],
            }
        )
        for body in (b'{"ok":true,', b'"nested":[{"password":"sensitive"}]}'):
            capture.send({"type": "http.response.body", "body": body})
        a, b = capture.previews(
            request("/search", b"source=a&source=b&access_token=sensitive")
        )
        self.assertEqual(json.loads(a)["query"]["source"], ["a", "b"])
        self.assertEqual(json.loads(a)["body"]["query"], "hello")
        self.assertTrue(json.loads(b)["ok"])
        self.assertNotIn("sensitive", a + b)
        self.assertNotIn("not-for-logs", a + b)

    def test_limits(self):
        capture = Capture()
        capture.output.add(b"x" * (MAX_BYTES + 1))
        capture.output.add(b"secret")
        self.assertFalse(capture.output.data)
        self.assertIn("未采集", capture.previews(request("/search"))[1])
        self.assertIn("已截断", preview("长" * (MAX_CHARS + 1)))
