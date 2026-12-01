"""Tiny in-process scheduler: runs the free update once a day at REFRESH_HOUR (Oslo time). Uses no credits."""
import threading, time, logging
from datetime import datetime
from zoneinfo import ZoneInfo
from . import config, db, ingest
log = logging.getLogger("dealfinder"); lock = threading.Lock()
def run_now(job=None):
    if not lock.acquire(blocking=False): return False
    def go():
        try: (job or ingest.update_all)()
        except Exception: log.exception("update failed")
        finally: lock.release()
    threading.Thread(target=go, daemon=True).start(); return True
def running(): return lock.locked()
def loop():
    last = None
    while True:
        n = datetime.now(ZoneInfo(config.TZ))
        if n.hour == config.REFRESH_HOUR and last != n.date():
            last = n.date(); run_now()
        time.sleep(60)
def start():
    if config.SCHEDULER: threading.Thread(target=loop, daemon=True).start()
