"""VYUH Phase 2 durable background worker.

Uses PostgreSQL (or SQLite in local dev) as the durable source of truth.
Recovers automatically from crashes or Redis loss via expiring job leases.
"""

import logging
import os
import signal
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
API_DIR = ROOT / "services" / "api"
for p in (str(ROOT), str(API_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db.session import SessionLocal
from app.services.workflow_engine import process_one_job, record_worker_heartbeat

logging.basicConfig(level=logging.INFO, format="%(asctime)s [worker] %(levelname)s %(message)s")
logger = logging.getLogger("vyuh.worker")

_RUNNING = True


def _handle_signal(signum, _frame):
    global _RUNNING
    logger.info("Received signal %s; shutting down worker gracefully.", signum)
    _RUNNING = False


def run_worker_loop(
    worker_id: str | None = None,
    poll_interval: float = 2.0,
    run_once: bool = False,
) -> None:
    wid = worker_id or f"vyuh-worker-{socket.gethostname()}-{os.getpid()}"
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    logger.info("VYUH Phase 2 worker started (worker_id=%s)", wid)

    while _RUNNING:
        processed_any = False
        try:
            with SessionLocal() as db:
                record_worker_heartbeat(db, worker_id=wid)
                db.commit()
                job = process_one_job(db, worker_id=wid)
                if job is not None:
                    processed_any = True
                    logger.info("Processed job %s -> status=%s", job.id, job.status)
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)

        if run_once:
            break
        if not processed_any:
            time.sleep(poll_interval)


if __name__ == "__main__":
    once = os.getenv("WORKER_RUN_ONCE", "false").lower() == "true"
    run_worker_loop(run_once=once)
