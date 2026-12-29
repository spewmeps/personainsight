"""Best-effort Langfuse ingestion for individual profile model calls."""

import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

import httpx

logger = logging.getLogger(__name__)


def timestamp():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


@dataclass
class Generation:
    wid: str
    task: str
    fields: list[str]
    attempt: int
    start: str = field(default_factory=timestamp)
    model: str = ""
    messages: list | None = field(default=None, repr=False)
    output: str | None = field(default=None, repr=False)

    def send(self, error=None):
        base = os.getenv("LANGFUSE_BASE_URL", "").strip().rstrip("/")
        public = os.getenv("LANGFUSE_PUBLIC_KEY")
        secret = os.getenv("LANGFUSE_SECRET_KEY")
        if not (base and public and secret and self.wid and self.messages):
            return
        try:
            end = timestamp()
            trace_id = uuid4().hex
            common = {
                "name": f"{self.wid}_{self.task}",
                "input": self.messages,
                "output": self.output,
                "metadata": {"fields": self.fields, "attempt": self.attempt},
            }
            trace = dict(common, id=trace_id, userId=self.wid, timestamp=self.start)
            generation = dict(
                common,
                id=uuid4().hex[:16],
                traceId=trace_id,
                model=self.model,
                startTime=self.start,
                endTime=end,
            )
            if error:
                generation.update(level="ERROR", statusMessage=type(error).__name__)
            batch = [
                {"id": uuid4().hex, "type": kind, "timestamp": end, "body": body}
                for kind, body in (
                    ("trace-create", trace),
                    ("generation-create", generation),
                )
            ]
            response = httpx.post(
                base + "/api/public/ingestion",
                auth=(public, secret),
                json={"batch": batch},
                timeout=2,
            )
            response.raise_for_status()
            if response.json().get("errors"):
                logger.warning("Langfuse rejected profile events")
        except Exception:  # noqa: BLE001 - reporting must never affect publication
            # Never log payloads, credentials, or exception bodies.
            logger.warning("Langfuse profile reporting failed")
