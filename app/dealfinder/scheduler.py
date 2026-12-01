"""Tiny in-process scheduler: runs the free update once a day at REFRESH_HOUR (Oslo time). Uses no credits."""
import threading, time, logging
from datetime import datetime
from zoneinfo import ZoneInfo
from . import config, db, ingest
log = logging.getLogger("dealfinder"); lock = threading.Lock()
started = None   # when the running job began, for the time-left estimate
def _run(job):
    global started
    started = time.time()
    try: job()
    finally: started = None
def run_now(job=None):
    if not lock.acquire(blocking=False): return False
    def go():
        try: _run(job or ingest.update_all)
        except Exception: log.exception("update failed")
        finally: lock.release()
    threading.Thread(target=go, daemon=True).start(); return True
def queue(job):
    """Run job as soon as the current update (if any) finishes. Used for imports, so the button never refuses."""
    was_busy = lock.locked()
    def go():
        with lock:
            try: _run(job)
            except Exception: log.exception("queued job failed")
    threading.Thread(target=go, daemon=True).start(); return was_busy
def running(): return lock.locked()
def loop():
    last, last_tracked = None, time.time() - 3 * 3600 + 900     # first tracked check 15 min after start
    while True:
        n = datetime.now(ZoneInfo(config.TZ))
        if n.hour == config.REFRESH_HOUR and last != n.date():
            last = n.date(); run_now()
        elif time.time() - last_tracked > (3 if len(ingest.tracked_ids()) <= 100 else 6) * 3600 and not running():
            last_tracked = time.time(); run_now(ingest.refresh_tracked)   # tracked + alerts: 3 h, or 6 h for big lists
        time.sleep(60)
def start():
    if config.SCHEDULER: threading.Thread(target=loop, daemon=True).start()
