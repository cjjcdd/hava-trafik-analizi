-- Analyses adopted from the publications of the MobilityDB group (advisor: "do not rely on the book only").
--
-- (1) Broniewski, Tirmizi, Zimányi, Sakr (2022), "Using MobilityDB and Grafana for Aviation Trajectory Analysis",
--     Query 3 (time-weighted average speed, twAvg) and Query 4 (vertical rate during the first climb sequence).
DROP TABLE IF EXISTS r2.climb CASCADE;
CREATE TABLE r2.climb AS
WITH w AS (
  SELECT e.flightid, e.source, e.ident, e.kind, e.elev_m, e.t_in, e.t_out, f.vrate, f.geoalt, f.velocity, f.reliable,
         CASE e.kind WHEN 'DEP' THEN span(e.t_in, e.t_in + interval '20 minutes', true, true)
                     ELSE span(e.t_out - interval '20 minutes', e.t_out, true, true) END AS win
  FROM r2.events e JOIN r2.flights f USING (flightid)),
v AS (
  SELECT *, atValues(atTime(atTime(vrate, win), reliable),
                     CASE kind WHEN 'DEP' THEN floatspan '[1,50]' ELSE floatspan '[-50,-1]' END) AS phase
  FROM w WHERE atTime(vrate, win) IS NOT NULL),
s AS (   -- departures: FIRST climb sequence (take-off); arrivals: LAST descent sequence (final approach)
  SELECT *, sequenceN(phase, CASE kind WHEN 'DEP' THEN 1 ELSE numSequences(phase) END) AS seq
  FROM v WHERE phase IS NOT NULL)
SELECT flightid, source, ident, kind, extract(epoch FROM duration(timeSpan(seq))) AS phase_s,
       twAvg(seq) AS mean_vrate_ms,
       twAvg(atTime(velocity, timeSpan(seq))) AS mean_speed_ms,
       startValue(atTime(geoalt, timeSpan(seq))) - elev_m AS agl_start_m,
       endValue(atTime(geoalt, timeSpan(seq))) - elev_m AS agl_end_m
FROM s WHERE seq IS NOT NULL AND duration(timeSpan(seq)) >= interval '30 seconds';

-- height profile around the event, sampled every 30 s from the continuous trajectory
DROP TABLE IF EXISTS r2.profiles CASCADE;
CREATE TABLE r2.profiles AS
SELECT e.flightid, e.source, e.ident, e.kind, g.m AS minute,
       valueAtTimestamp(f.geoalt, CASE e.kind WHEN 'DEP' THEN e.t_in + g.m * interval '1 minute'
                                              ELSE e.t_out - g.m * interval '1 minute' END) - e.elev_m AS agl_m
FROM r2.events e JOIN r2.flights f USING (flightid)
CROSS JOIN (SELECT generate_series(0, 40) * 0.5 AS m) g;
DELETE FROM r2.profiles WHERE agl_m IS NULL;

-- (2) same paper: storage of state-vector rows versus one temporal value per flight (they report about 3:1).
--     Measured as real on-disk table sizes (heap + TOAST, no indexes) of two tables with the same attributes.
DROP TABLE IF EXISTS r2.storage CASCADE;
DROP TABLE IF EXISTS r2._st_rows, r2._st_flights, r2._st_trip, r2._st_xyrows;
CREATE TABLE r2._st_rows AS
  SELECT source, icao24, callsign, tpos, geom, velocity, vertrate, geoaltitude, baroaltitude
  FROM r2.points WHERE reason IS NULL AND NOT onground;
CREATE TABLE r2._st_flights AS
  SELECT source, icao24, callsign, trip, velocity, vrate, geoalt, baroalt FROM r2.flights;
CREATE TABLE r2._st_trip AS SELECT source, icao24, callsign, trip FROM r2.flights;
CREATE TABLE r2._st_xyrows AS SELECT source, icao24, callsign, tpos, geom FROM r2._st_rows;
CREATE TABLE r2.storage AS
SELECT 'konum + 4 öznitelik'::text AS content,
       (SELECT count(*) FROM r2._st_rows) AS rows, (SELECT count(*) FROM r2._st_flights) AS flights,
       pg_table_size('r2._st_rows') AS row_bytes, pg_table_size('r2._st_flights') AS temporal_bytes
UNION ALL
SELECT 'yalnız konum', (SELECT count(*) FROM r2._st_xyrows), (SELECT count(*) FROM r2._st_trip),
       pg_table_size('r2._st_xyrows'), pg_table_size('r2._st_trip');
ALTER TABLE r2.storage ADD COLUMN ratio float;
UPDATE r2.storage SET ratio = row_bytes::float / temporal_bytes;
DROP TABLE r2._st_rows, r2._st_flights, r2._st_trip, r2._st_xyrows;

-- (3) Schoemans, Sakr, Zimányi (2023): the temporal distance of linearly moving points has its minimum in general
--     BETWEEN the observations (turning points). Comparison with the point-based alternative "join the state
--     vectors of the same snapshot time" for all candidate pairs of the weekly day.
DROP TABLE IF EXISTS r2.sample_vs_continuous CASCADE;
CREATE TABLE r2.sample_vs_continuous AS
WITH pt AS (
  SELECT f.flightid, p.et, p.geom
  FROM r2.flights f JOIN r2.points p ON p.source = f.source AND p.icao24 = f.icao24 AND p.reason IS NULL
       AND NOT p.onground AND p.tpos >= f.t0 AND p.tpos <= f.t1
  WHERE f.source = 'weekly'),
j AS (
  SELECT c.fa, c.fb, min(ST_Distance(a.geom, b.geom)) AS sample_min_m, count(*) AS common_snapshots
  FROM r2.safety_pairs c JOIN pt a ON a.flightid = c.fa JOIN pt b ON b.flightid = c.fb AND b.et = a.et
  WHERE c.source = 'weekly' GROUP BY c.fa, c.fb)
SELECT c.fa, c.fb, nearestApproachDistance(x.trip, y.trip) AS exact_min_m, j.sample_min_m,
       COALESCE(j.common_snapshots, 0) AS common_snapshots
FROM r2.safety_pairs c
JOIN r2.flights x ON x.flightid = c.fa JOIN r2.flights y ON y.flightid = c.fb
LEFT JOIN j ON j.fa = c.fa AND j.fb = c.fb
WHERE c.source = 'weekly';

SELECT source, ident, kind, count(*) AS flights, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY mean_vrate_ms)::numeric, 2) AS med_vrate,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY mean_speed_ms)::numeric, 1) AS med_speed
FROM r2.climb GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
SELECT content, rows, flights, pg_size_pretty(row_bytes) AS row_size, pg_size_pretty(temporal_bytes) AS temporal_size,
       round(ratio::numeric, 2) AS ratio FROM r2.storage;
SELECT count(*) AS pairs, count(*) FILTER (WHERE exact_min_m <= 5556) AS exact_within_3nm,
       count(*) FILTER (WHERE sample_min_m <= 5556) AS sample_within_3nm,
       count(*) FILTER (WHERE exact_min_m <= 5556 AND (sample_min_m IS NULL OR sample_min_m > 5556)) AS missed_3nm,
       count(*) FILTER (WHERE exact_min_m <= 1000) AS exact_within_1km,
       count(*) FILTER (WHERE exact_min_m <= 1000 AND (sample_min_m IS NULL OR sample_min_m > 1000)) AS missed_1km,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY sample_min_m - exact_min_m)::numeric, 1) AS med_overestimate_m,
       round(percentile_cont(0.99) WITHIN GROUP (ORDER BY sample_min_m - exact_min_m)::numeric, 1) AS p99_overestimate_m
FROM r2.sample_vs_continuous;
