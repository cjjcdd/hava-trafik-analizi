import os
from pathlib import Path
import psycopg
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
# Istanbul analysis box + 0.5 deg load buffer
BOX = dict(lamin=40.3, lomin=27.5, lamax=41.9, lomax=30.5)
BUF = 0.5
LOAD = (BOX["lamin"] - BUF, BOX["lamax"] + BUF, BOX["lomin"] - BUF, BOX["lomax"] + BUF)
COLS = ["time", "icao24", "lat", "lon", "velocity", "heading", "vertrate", "callsign", "onground",
        "alert", "spi", "squawk", "baroaltitude", "geoaltitude", "lastposupdate", "lastcontact"]
def connect():
    return psycopg.connect(host=os.environ["PGHOST"], port=os.environ["PGPORT"], user=os.environ["PGUSER"],
                           password=os.environ["PGPASSWORD"], dbname=os.environ["PGDATABASE"], autocommit=True)
