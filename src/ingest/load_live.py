#!/usr/bin/env python3
"""Load the live-collector files (data/raw/live/*.csv.gz) into r2.liveinput.

Usage: load_live.py [CUTOFF_UTC]      default cutoff 2026-12-01 (rows with time >= cutoff are skipped)

The load is idempotent (TRUNCATE + reload) and freezes a snapshot, so every number derived
from r2 refers to the same data even while the collector keeps appending.
A truncated last gzip member (crash during a poll) is tolerated: complete lines are kept.
"""
import csv, gzip, io, os, sys, zlib
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, COLS, ROOT

FILE_COLS = COLS + ["request_time"]


def read_lines(path):
    """Yield decoded lines; stop quietly (but report) at a damaged gzip tail."""
    try:
        with gzip.open(path, "rt", newline="") as fh:
            yield from fh
    except (EOFError, OSError, zlib.error) as exc:
        print(f"  warning: {path.name}: stopped at damaged block ({exc})")


def main():
    cutoff = datetime.fromisoformat(sys.argv[1] if len(sys.argv) > 1 else "2026-12-01").replace(tzinfo=timezone.utc)
    cut = int(cutoff.timestamp())
    files = sorted((ROOT / "data/raw/live").glob("*.csv.gz"))
    with connect() as conn, conn.transaction(), conn.cursor() as cur:
        cur.execute("TRUNCATE r2.liveinput, r2.live_load_log")
        cur.execute("INSERT INTO r2.live_meta VALUES (%s) ON CONFLICT (only_row) DO UPDATE SET cutoff = excluded.cutoff",
                    (cutoff,))
        total = 0
        for f in files:
            buf, n_file, n_kept, n_bad = io.StringIO(), 0, 0, 0
            out = csv.writer(buf)
            for rec in csv.reader(read_lines(f)):
                if rec[:1] == ["time"]:
                    continue
                n_file += 1
                if len(rec) != len(FILE_COLS):
                    n_bad += 1
                    continue
                if int(rec[0]) >= cut:
                    continue
                out.writerow(rec)
                n_kept += 1
            if n_kept:
                with cur.copy(f"COPY r2.liveinput({','.join(FILE_COLS)}) FROM STDIN WITH (FORMAT csv)") as cp:
                    cp.write(buf.getvalue())
            cur.execute("INSERT INTO r2.live_load_log VALUES (%s,%s,%s,%s)", (f.name, n_file, n_kept, n_bad))
            total += n_kept
            print(f"{f.name}: read {n_file:,} kept {n_kept:,} malformed {n_bad}")
        print(f"loaded {total:,} live rows with time < {cutoff.isoformat()}")


if __name__ == "__main__":
    main()
