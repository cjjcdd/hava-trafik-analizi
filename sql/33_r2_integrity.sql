-- Integrity of every derived table, checked against the cleaned points. Any non-zero "violations" is an error.
-- Reason for this script: in MobilityDB 1.3.0, transform() changes its INPUT value in place. A mere SELECT that
-- calls transform() on a stored column can overwrite short, in-line values in the buffer cache (no error, no
-- UPDATE). Never call transform() on a stored temporal column; rebuild the instants with ST_Transform instead.
-- This script proves that every derived temporal value and geometry still agrees with the cleaned points.
DROP TABLE IF EXISTS r2.integrity;
CREATE TABLE r2.integrity(check_name text, checked bigint, violations bigint);

-- materialise the instants first (joining unnest() output directly makes the planner choose a quadratic plan)
CREATE TEMP TABLE _pt AS SELECT source, icao24, tpos AS t, geom, geoaltitude, baroaltitude, velocity, vertrate
  FROM r2.points WHERE reason IS NULL AND NOT onground;
CREATE INDEX ON _pt(source, icao24, t);
CREATE TEMP TABLE _fi AS SELECT f.flightid, f.source, f.icao24, getTimestamp(x.a) AS t, getValue(x.a) AS geom
  FROM r2.flights f CROSS JOIN LATERAL unnest(instants(f.trip)) x(a);
CREATE TEMP TABLE _fa AS
  SELECT v.name, f.source, f.icao24, getTimestamp(x.a) AS t, getValue(x.a) AS val
  FROM r2.flights f
  CROSS JOIN LATERAL (VALUES ('geoalt', f.geoalt), ('baroalt', f.baroalt), ('velocity', f.velocity), ('vrate', f.vrate)) v(name, seq)
  CROSS JOIN LATERAL unnest(instants(v.seq)) x(a);
ANALYZE _pt; ANALYZE _fi; ANALYZE _fa;

-- trajectories: an instant that carries the time of a cleaned point must be exactly at that point ...
INSERT INTO r2.integrity
SELECT 'flights.trip = cleaned point at the same time', count(*), count(*) FILTER (WHERE NOT ST_DWithin(p.geom, i.geom, 0.01))
FROM _fi i JOIN _pt p USING (source, icao24, t);
-- ... and every instant (also the interpolated ones at call-sign changes) lies inside the study area + buffer
INSERT INTO r2.integrity
SELECT 'flights.trip inside study area + buffer', count(*), count(*) FILTER (WHERE NOT ST_DWithin(i.geom, s.box, s.buffer_m + 1))
FROM _fi i CROSS JOIN r2.study_area s;
INSERT INTO r2.integrity
SELECT 'flights.' || a.name || ' = cleaned value at the same time', count(*),
       count(*) FILTER (WHERE abs(a.val - CASE a.name WHEN 'geoalt' THEN p.geoaltitude WHEN 'baroalt' THEN p.baroaltitude
                                              WHEN 'velocity' THEN p.velocity ELSE p.vertrate END) > 1e-6)
FROM _fa a JOIN _pt p USING (source, icao24, t) GROUP BY a.name;
-- stored derived columns agree with the stored trajectory
INSERT INTO r2.integrity
SELECT 'flights.length_m and traj match trip', count(*),
       count(*) FILTER (WHERE abs(length_m - length(trip)) > 0.01 OR NOT ST_Equals(traj, trajectory(trip)))
FROM r2.flights;

INSERT INTO r2.integrity
SELECT 'heat cells touch the analysis box', count(*),
       count(*) FILTER (WHERE NOT ST_Intersects(ST_MakeEnvelope(h.cx, h.cy, h.cx + 3000, h.cy + 3000, 32635), ST_Buffer(s.box, 1)))
FROM r2.heat_spatial h CROSS JOIN r2.study_area s;
INSERT INTO r2.integrity
SELECT 'noise_low inside study area + buffer', count(*), count(*) FILTER (WHERE NOT ST_DWithin(getValue(x.a), s.box, s.buffer_m + 1))
FROM r2.noise_low l CROSS JOIN r2.study_area s CROSS JOIN LATERAL unnest(instants(l.lowtrip)) x(a);
INSERT INTO r2.integrity
SELECT 'noise_low positions equal the flight at the same time', count(*),
       count(*) FILTER (WHERE valueAtTimestamp(f.trip, getTimestamp(x.a)) IS NOT NULL
                          AND NOT ST_DWithin(valueAtTimestamp(f.trip, getTimestamp(x.a)), getValue(x.a), 0.01))
FROM r2.noise_low l JOIN r2.flights f USING (flightid) CROSS JOIN LATERAL unnest(instants(l.lowtrip)) x(a);
INSERT INTO r2.integrity
SELECT 'noise grid cells inside study area + buffer', count(*), count(*) FILTER (WHERE NOT ST_DWithin(g.geom, s.box, s.buffer_m + 1500))
FROM r2.noise_grid g CROSS JOIN r2.study_area s;
INSERT INTO r2.integrity
SELECT 'ring points 30 km from the airport', count(*), count(*) FILTER (WHERE abs(ST_Distance(c.geom, z.pt) - 30000) > 1500)
FROM r2.ring_points c JOIN public.airportzone z USING (ident);
INSERT INTO r2.integrity
SELECT 'safety positions inside study area + buffer and within threshold', count(*),
       count(*) FILTER (WHERE NOT ST_DWithin(e.pa, s.box, s.buffer_m + 1) OR NOT ST_DWithin(e.pb, s.box, s.buffer_m + 1)
                          OR e.h_min_m > t.h_m + 1 OR abs(ST_Distance(e.pa, e.pb) - e.h_min_m) > 5)
FROM r2.safety_events e JOIN r2.safety_threshold t USING (thr) CROSS JOIN r2.study_area s;
INSERT INTO r2.integrity
SELECT 'events lie within their flight', count(*), count(*) FILTER (WHERE e.t_in < f.t0 OR e.t_out > f.t1 OR e.alt_in IS NULL OR abs(e.alt_in) > 20000 OR abs(e.alt_out) > 20000)
FROM r2.events e JOIN r2.flights f USING (flightid);
INSERT INTO r2.integrity
SELECT 'QGIS segments inside study area + buffer', count(*), count(*) FILTER (WHERE NOT ST_CoveredBy(q.geom, ST_Buffer(s.box, s.buffer_m + 60)))
FROM qgis.segments q CROSS JOIN r2.study_area s;
INSERT INTO r2.integrity
SELECT 'QGIS segments equal the flight', count(*),
       count(*) FILTER (WHERE ST_DWithin(valueAtTimestamp(f.trip, q.start_t AT TIME ZONE 'Europe/Istanbul'),
                                         ST_StartPoint(q.geom), 0.01) IS NOT TRUE)
FROM qgis.segments q JOIN r2.flights f USING (flightid);

SELECT * FROM r2.integrity ORDER BY violations DESC, check_name;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM r2.integrity WHERE violations > 0 OR checked = 0) THEN
    RAISE EXCEPTION 'integrity check failed, see r2.integrity';
  END IF;
END $$;
