"""Start a real daemon before creating data, verify restart and graceful shutdown."""

import os
import subprocess
import sys
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4

from personainsight.core.config import ROOT, configure
from personainsight.repositories.database import transaction
from personainsight.services.site import Site


def start():
    return subprocess.Popen(
        [sys.executable, "-m", "example", "worker-all", "--interval", "0.15"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        text=True,
    )


def ready(worker):
    assert '"started"' in worker.stdout.readline()


def published(worker, site):
    end = monotonic() + 60
    while monotonic() < end:
        assert worker.poll() is None
        if (
            site.get("published")
            and not site.execute(
                "SELECT 1 FROM spark_persona_core_sync_pending_user WHERE owner_id=%s",
                (site.owner,),
            ).fetchone()
        ):
            return site.publication()["memories"]
        sleep(0.1)
    raise TimeoutError(site.sync_status(site.version()))


def stop(worker):
    worker.terminate()
    output, _ = worker.communicate(timeout=60)
    assert worker.returncode == 0, output
    return output


def run():
    configure()
    with patch.dict(
        os.environ, MEM0_PROFILE_SCHEDULER="0", MEM0_TENANT="worker-test-" + uuid4().hex
    ):
        worker = start()
        site = None
        try:
            ready(worker)
            site = Site("yi")
            before = published(worker, site)
            assert before
            assert '"succeeded"' in stop(worker)
            key = next(k for k in site.visible() if k != site.identity_id)
            site.withdraw(key)
            assert site.sync_status(site.version())["priority"] == 0
            worker = start()
            ready(worker)
            after = published(worker, site)
            assert all(key not in c["refs"] for c in after.values())
            output = stop(worker)
            assert '"priority": 0' in output and '"succeeded"' in output
            print(
                "PASS discovery, publication, graceful shutdown, pending withdrawal recovered after restart"
            )
        finally:
            if worker.poll() is None:
                stop(worker)
            if site:
                site.engine.reconcile([])
                site.engine.close()
                site.db.close()
                with transaction() as cur:
                    for table in (
                        "spark_persona_core_source_change_log",
                        "spark_persona_core_sync_source_state",
                        "spark_persona_core_memory_delete_task",
                        "spark_persona_core_memory_source_ref",
                        "spark_persona_core_sync_audit_log",
                        "spark_persona_core_sync_task",
                        "spark_persona_core_source_record",
                        "spark_persona_core_sync_user_state",
                        "spark_persona_core_source_revision",
                        "spark_persona_core_sync_pending_user",
                    ):
                        cur.execute(
                            f"DELETE FROM {table} WHERE owner_id=%s", (site.owner,)
                        )


if __name__ == "__main__":
    run()
