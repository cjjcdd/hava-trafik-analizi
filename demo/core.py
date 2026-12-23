"""Pure-Python re-implementation of two analysis rules, for the interactive demo.

The reference implementation is the ST-SQL in sql/ (MobilityDB). These functions use the same definitions on
straight-line, constant-velocity inputs, so a reviewer can try the logic without a database:

* cpa_events(...)    : closest point of approach of two aircraft, and whether they form a candidate proximity event
                       (horizontal distance below H and vertical separation below V at the same time, 1 s sampling),
                       as in sql/25_r2_safety.sql / sql/36_r2_cpa.sql.
* classify_movement(): take-off / landing rule of sql/23_r2_events.sql (start below A m above field elevation,
                       height change above G m, and a climb / descent phase with vertical rate in [1, 50] / [-50, -1] m/s).

demo/test_core.py cross-checks cpa() against MobilityDB nearestApproachDistance on random inputs.
"""
import math
from dataclasses import dataclass

NM = 1852.0


@dataclass
class Aircraft:
    x: float      # m, local metric frame (east)
    y: float      # m (north)
    z: float      # m, barometric altitude at t = 0
    speed: float  # m/s
    heading: float  # degrees, 0 = north, clockwise
    vz: float = 0.0  # m/s

    def at(self, t):
        h = math.radians(self.heading)
        return (self.x + self.speed * math.sin(h) * t, self.y + self.speed * math.cos(h) * t, self.z + self.vz * t)


def cpa(a: Aircraft, b: Aircraft, window_s: float = 600.0):
    """Horizontal CPA over t in [0, window_s]: (t_cpa, horizontal_m, vertical_m)."""
    ha, hb = math.radians(a.heading), math.radians(b.heading)
    dvx = a.speed * math.sin(ha) - b.speed * math.sin(hb)
    dvy = a.speed * math.cos(ha) - b.speed * math.cos(hb)
    dx, dy = a.x - b.x, a.y - b.y
    v2 = dvx * dvx + dvy * dvy
    t = 0.0 if v2 == 0 else min(max(-(dx * dvx + dy * dvy) / v2, 0.0), window_s)
    pa, pb = a.at(t), b.at(t)
    return t, math.hypot(pa[0] - pb[0], pa[1] - pb[1]), abs(pa[2] - pb[2])


def cpa_events(a: Aircraft, b: Aircraft, h_m: float = 3 * NM, v_m: float = 245.0, window_s: float = 600.0):
    """Candidate-event period: times (1 s grid) at which both thresholds hold at once. Returns dict."""
    t_cpa, h, v = cpa(a, b, window_s)
    hold = []
    for k in range(int(window_s) + 1):
        pa, pb = a.at(k), b.at(k)
        if math.hypot(pa[0] - pb[0], pa[1] - pb[1]) < h_m and abs(pa[2] - pb[2]) < v_m:
            hold.append(k)
    return dict(t_cpa=t_cpa, cpa_h_m=h, dz_at_cpa_m=v, is_event=bool(hold),
                t_start=hold[0] if hold else None, t_end=hold[-1] if hold else None,
                duration_s=(hold[-1] - hold[0] + 1) if hold else 0,
                horizontal_only=h < h_m, vertical_at_cpa_ok=v < v_m)


def classify_movement(times_s, agl_m, a_m=800.0, g_m=100.0, climb=(1.0, 50.0)):
    """times_s, agl_m: samples inside the 10 km zone (height above field elevation). Returns 'DEP' | 'ARR' | 'DEP+ARR' | 'none'."""
    if len(times_s) != len(agl_m) or len(agl_m) < 2:
        raise ValueError("en az iki örnek ve eşit uzunlukta zaman/yükseklik listesi gerekir")
    vr = [(agl_m[i + 1] - agl_m[i]) / (times_s[i + 1] - times_s[i]) for i in range(len(agl_m) - 1) if times_s[i + 1] > times_s[i]]
    gain = agl_m[-1] - agl_m[0]
    dep = agl_m[0] < a_m and gain > g_m and any(climb[0] <= v <= climb[1] for v in vr)
    arr = agl_m[-1] < a_m and -gain > g_m and any(-climb[1] <= v <= -climb[0] for v in vr)
    return "DEP+ARR" if dep and arr else "DEP" if dep else "ARR" if arr else "none"
