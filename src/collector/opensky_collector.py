#!/usr/bin/env python3
"""OpenSky live collector for the Istanbul box.

Polls GET /states/all for lamin=40.3, lomin=27.5, lamax=41.9, lomax=30.5
(~4.8 sq deg -> 1 credit/call) every POLL_S seconds with OAuth2 client credentials.
Writes data/raw/live/YYYY-MM-DD.csv.gz (UTC day) with the weekly-dataset column
order plus request_time. Docs: https://openskynetwork.github.io/opensky-api/rest.html
"""
import csv, gzip, logging, os, signal, sys, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
TOKEN_URL = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
API = "https://opensky-network.org/api/states/all"
BBOX = dict(lamin=40.3, lomin=27.5, lamax=41.9, lomax=30.5)
POLL_S = 30
MIN_REMAINING = 200
OUT = ROOT / "data/raw/live"
COLS = ["time", "icao24", "lat", "lon", "velocity", "heading", "vertrate", "callsign",
        "onground", "alert", "spi", "squawk", "baroaltitude", "geoaltitude",
        "lastposupdate", "lastcontact", "request_time"]

(ROOT / "logs").mkdir(exist_ok=True)
logging.basicConfig(filename=ROOT / "logs/collector.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("collector")


class Tokens:
    def __init__(self):
        self.cid = os.environ.get("OPENSKY_CLIENT_ID", "")
        self.sec = os.environ.get("OPENSKY_CLIENT_SECRET", "")
        self.tok, self.exp = None, 0.0

    def headers(self):
        if not self.cid:
            return {}
        if not self.tok or time.time() > self.exp:
            r = requests.post(TOKEN_URL, data=dict(grant_type="client_credentials",
                              client_id=self.cid, client_secret=self.sec), timeout=20)
            r.raise_for_status()
            j = r.json()
            self.tok = j["access_token"]
            self.exp = time.time() + j.get("expires_in", 1800) - 60
            log.info("token refreshed")
        return {"Authorization": f"Bearer {self.tok}"}


def row(s, t, rt):
    # state vector index: 0 icao24,1 callsign,3 time_position,4 last_contact,5 lon,6 lat,
    # 7 baro,8 on_ground,9 velocity,10 track,11 vert_rate,13 geo_alt,14 squawk,15 spi
    if s[5] is None or s[6] is None:
        return None
    return [t, s[0], s[6], s[5], s[9], s[10], s[11], (s[1] or "").strip(), s[8], "",
            s[15], s[14], s[7], s[13], s[3], s[4], rt]


STATE = ROOT / "data/raw/live/.last_poll"


def append(rows, day):
    """Each poll is written as one complete gzip member and fsynced, so a crash/power loss
    can only damage the poll being written (readers tolerate a truncated tail)."""
    import io
    p = OUT / f"{day}.csv.gz"
    buf = io.StringIO()
    w = csv.writer(buf)
    if not p.exists():
        w.writerow(COLS)
    w.writerows(rows)
    with open(p, "ab") as f:
        f.write(gzip.compress(buf.getvalue().encode(), 3))
        f.flush(); os.fsync(f.fileno())


def stop(*_):
    log.info("signal received, exiting cleanly")
    sys.exit(0)


def respect_spacing():
    """After a restart never poll sooner than POLL_S after the previous request (protects credits)."""
    try:
        wait = POLL_S - (time.time() - float(STATE.read_text()))
        if wait > 0:
            time.sleep(wait)
    except (FileNotFoundError, ValueError):
        pass


def main():
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    OUT.mkdir(parents=True, exist_ok=True)
    tk = Tokens()
    if not tk.cid:
        log.warning("no client credentials: anonymous mode (400 credits/day) - NOT sufficient for 30 s polling")
    backoff = POLL_S
    while True:
        respect_spacing()
        t0 = time.time()
        try:
            STATE.write_text(str(t0))
            r = requests.get(API, params=BBOX, headers=tk.headers(), timeout=30)
            if r.status_code == 401:
                tk.tok = None; continue
            if r.status_code == 429:
                wait = int(r.headers.get("X-Rate-Limit-Retry-After-Seconds", 3600))
                log.error("429, sleeping %s s", wait); time.sleep(wait + 5); continue
            if r.status_code >= 500:
                raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status()
            rem = r.headers.get("X-Rate-Limit-Remaining")
            j = r.json()
            t = j.get("time"); st = j.get("states") or []
            rt = datetime.now(timezone.utc).isoformat(timespec="seconds")
            rows = [x for x in (row(s, t, rt) for s in st) if x]
            if rows:
                append(rows, datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"))
            log.info("t=%s states=%d rows=%d remaining=%s", t, len(st), len(rows), rem)
            if rem is not None and int(rem) < MIN_REMAINING:
                log.error("remaining credits %s < %d: pausing 30 min (daily quota refills)", rem, MIN_REMAINING)
                time.sleep(1800); continue
            backoff = POLL_S
        except SystemExit:
            raise
        except Exception as e:
            backoff = min(backoff * 2, 600)
            log.error("error %s; backoff %d s", e, backoff)
        time.sleep(max(1, max(backoff, POLL_S) - (time.time() - t0)) if backoff > POLL_S else max(1, POLL_S - (time.time() - t0)))


if __name__ == "__main__":
    main()
