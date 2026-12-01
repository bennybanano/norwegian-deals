"""Tiny in-process scheduler: runs the nightly refresh once a day at REFRESH_HOUR (Oslo time)."""
import threading, time, logging
from datetime import datetime
from zoneinfo import ZoneInfo
from . import config, db, ingest
log = logging.getLogger("dealfinder"); lock = threading.Lock()
def run_now():
    if not lock.acquire(blocking=False): return False
    def go():
        try: ingest.nightly()
        except Exception: log.exception("nightly failed")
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
