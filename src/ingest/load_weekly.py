#!/usr/bin/env python3
"""Stream OpenSky weekly state-vector day (hourly csv.tar), filter to Istanbul box+buffer, COPY into FlightsInput.
Nothing is written to disk except a per-hour progress marker. Usage: load_weekly.py 2022-06-27 [hours...]"""
import io, sys, tarfile, gzip, time, subprocess
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import pandas as pd, requests
from common import connect, LOAD, COLS, ROOT
BASE = "https://s3.opensky-network.org/data-samples/states"
day = sys.argv[1]
hours = [int(h) for h in sys.argv[2:]] or range(24)
la0, la1, lo0, lo1 = LOAD
conn = connect()
(ROOT / "data/interim").mkdir(parents=True, exist_ok=True)
conn.execute("CREATE TABLE IF NOT EXISTS load_log(source text, part text, rows bigint, scanned bigint, loaded_at timestamptz default now(), primary key(source, part))")
for h in hours:
    part = f"{day}-{h:02d}"
    if conn.execute("SELECT 1 FROM load_log WHERE source='weekly' AND part=%s", (part,)).fetchone():
        print(part, "already loaded"); continue
    url = f"{BASE}/{day}/{h:02d}/states_{day}-{h:02d}.csv.tar"
    t0 = time.time(); scanned = kept = 0
    tmp = ROOT / "data/interim" / f"{part}.csv.tar"
    subprocess.run(["curl", "-sS", "--fail", "--retry", "8", "--retry-delay", "5", "--retry-all-errors",
                    "-C", "-", "--max-time", "1200", "-o", str(tmp), url], check=True)
    tf = tarfile.open(tmp, mode="r")
    m = tf.next()
    gz = gzip.GzipFile(fileobj=tf.extractfile(m))
    if True:
        with conn.transaction(), conn.cursor() as cur, cur.copy(
                "COPY FlightsInput(Et,ICAO24,Lat,Lon,Velocity,Heading,VertRate,CallSign,OnGround,Alert,SPI,Squawk,"
                "BaroAltitude,GeoAltitude,LastPosUpdate,LastContact,source) FROM STDIN WITH (FORMAT csv)") as cp:
            for ch in pd.read_csv(gz, chunksize=1_000_000, dtype={"squawk": str, "callsign": str, "icao24": str}):
                scanned += len(ch)
                ch = ch[ch.lat.between(la0, la1) & ch.lon.between(lo0, lo1)].copy()
                ch["source"] = "weekly"
                kept += len(ch)
                buf = io.StringIO(); ch[COLS + ["source"]].to_csv(buf, header=False, index=False)
                cp.write(buf.getvalue())
    conn.execute("INSERT INTO load_log(source,part,rows,scanned) VALUES('weekly',%s,%s,%s)", (part, kept, scanned))
    tmp.unlink(missing_ok=True)
    print(f"{part}: scanned {scanned:,} kept {kept:,} in {time.time()-t0:.0f}s", flush=True)
