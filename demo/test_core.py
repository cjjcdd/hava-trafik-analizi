#!/usr/bin/env python3
"""Cross-check of demo/core.py against MobilityDB (needs the project database; skipped otherwise).

    set -a; . ./.env; set +a; env -u PYTHONPATH .venv/bin/python demo/test_core.py
"""
import math, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import Aircraft, cpa, classify_movement

def unit_tests():
    # head-on, same altitude: closest at the midpoint in time
    a = Aircraft(-10000, 0, 9000, 200, 90); b = Aircraft(10000, 0, 9000, 200, 270)
    t, h, v = cpa(a, b); assert abs(t - 50) < 1e-9 and h < 1e-6 and v == 0
    # parallel, same velocity: constant distance, CPA at t = 0
    a = Aircraft(0, 0, 9000, 200, 0); b = Aircraft(3000, 0, 9300, 200, 0)
    t, h, v = cpa(a, b); assert t == 0 and abs(h - 3000) < 1e-9 and v == 300
    assert classify_movement([0, 60, 120, 180], [100, 400, 800, 1200]) == "DEP"
    assert classify_movement([0, 60, 120, 180], [1200, 800, 400, 100]) == "ARR"
    assert classify_movement([0, 60, 120], [3000, 3010, 3020]) == "none"
    print("birim testleri tamam")

def sql_check(n=30):
    import psycopg
    c = psycopg.connect(host=os.environ["PGHOST"], port=os.environ["PGPORT"], user=os.environ["PGUSER"],
                        password=os.environ["PGPASSWORD"], dbname=os.environ["PGDATABASE"]).cursor()
    random.seed(7); worst = 0.0
    for _ in range(n):
        a = Aircraft(random.uniform(-20000, 20000), random.uniform(-20000, 20000), 0, random.uniform(100, 250), random.uniform(0, 360))
        b = Aircraft(random.uniform(-20000, 20000), random.uniform(-20000, 20000), 0, random.uniform(100, 250), random.uniform(0, 360))
        T = 600
        def trip(p):
            q = p.at(T)
            return f"SRID=32635;[Point({p.x} {p.y})@2022-06-27 00:00:00+00, Point({q[0]} {q[1]})@2022-06-27 00:10:00+00]"
        c.execute("SELECT nearestApproachDistance(%s::tgeompoint, %s::tgeompoint)", (trip(a), trip(b)))
        sql = c.fetchone()[0]
        _, py, _ = cpa(a, b, T)
        worst = max(worst, abs(sql - py))
    print(f"MobilityDB nearestApproachDistance ile {n} rastgele çift: en büyük fark {worst:.6f} m")
    assert worst < 1e-3

if __name__ == "__main__":
    unit_tests()
    if os.environ.get("PGHOST"):
        sql_check()
    else:
        print("PGHOST yok: SQL karşılaştırması atlandı")
