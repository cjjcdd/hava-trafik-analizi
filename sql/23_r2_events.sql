-- Take-offs / landings at LTFM and LTFJ (Q3) and box entry / exit sectors (Q4) on the r2 trajectories.
-- Classification rule unchanged from Report 1 (10_events.sql, adapted from book Query 5.2):
--   DEP: inside the 10 km zone the segment starts < 800 m above field elevation, gains > 100 m and contains
--        a climb phase atValues(vrate, [1,50]);  ARR: mirrored (ends low, loses > 100 m, vrate in [-50,-1]).
DROP TABLE IF EXISTS r2.events CASCADE;
CREATE TABLE r2.events AS
WITH inz AS (
  SELECT f.flightid, f.source, z.ident, z.elev_m, atGeometry(f.trip, z.zone10k) AS ztrip, f.vrate, f.geoalt
  FROM r2.flights f JOIN public.airportzone z ON eIntersects(f.trip, z.zone10k)),
alt AS (
  SELECT *, atTime(geoalt, timeSpan(ztrip)) AS zalt, atTime(vrate, timeSpan(ztrip)) AS zvr
  FROM inz WHERE ztrip IS NOT NULL),
k AS (
  SELECT flightid, source, ident, elev_m, startTimestamp(ztrip) AS t_in, endTimestamp(ztrip) AS t_out,
    startValue(zalt) AS alt_in, endValue(zalt) AS alt_out,
    CASE WHEN startValue(zalt) - elev_m < 800 AND endValue(zalt) - startValue(zalt) > 100
              AND atValues(zvr, floatspan '[1,50]') IS NOT NULL THEN 'DEP'
         WHEN endValue(zalt) - elev_m < 800 AND startValue(zalt) - endValue(zalt) > 100
              AND atValues(zvr, floatspan '[-50,-1]') IS NOT NULL THEN 'ARR' END AS kind
  FROM alt)
SELECT flightid, source, ident, kind, elev_m, t_in, t_out, alt_in, alt_out,
       CASE kind WHEN 'DEP' THEN t_in ELSE t_out END AS t_event,
       NULL::text AS sector, NULL::float AS edge_dist_m
FROM k WHERE kind IS NOT NULL;
ALTER TABLE r2.events ADD PRIMARY KEY (flightid, ident, kind);

-- Q4: sector of the point where the departure leaves / the arrival enters the analysis box,
-- as a compass octant seen from the box centre. > 25 km from the boundary = "inside box" (undetermined).
WITH c AS (SELECT box, ST_Centroid(box) AS ctr FROM r2.study_area),
x AS (
  SELECT e.flightid, e.ident, e.kind, c.ctr, c.box,
    CASE WHEN e.kind = 'DEP' THEN endValue(atGeometry(f.trip, c.box))
         ELSE startValue(atGeometry(f.trip, c.box)) END AS p
  FROM r2.events e JOIN r2.flights f USING (flightid) CROSS JOIN c),
y AS (
  SELECT flightid, ident, kind, ST_Distance(p, ST_Boundary(box)) AS d,
    floor(mod((degrees(atan2(ST_X(p) - ST_X(ctr), ST_Y(p) - ST_Y(ctr))) + 360 + 22.5)::numeric, 360) / 45)::int AS s
  FROM x WHERE p IS NOT NULL)
UPDATE r2.events e SET edge_dist_m = y.d,
  sector = CASE WHEN y.d < 25000 THEN (ARRAY['K','KD','D','GD','G','GB','B','KB'])[y.s + 1] ELSE 'Kutu içi' END
FROM y WHERE (e.flightid, e.ident, e.kind) = (y.flightid, y.ident, y.kind);

-- Hourly movements per airport on the full local calendar (hours without any poll stay absent;
-- hours with coverage < 0.8 are flagged and excluded from comparisons between days).
CREATE OR REPLACE VIEW r2.hourly_movements AS
SELECT c.source, a.ident,
       (c.hour_utc AT TIME ZONE 'Europe/Istanbul')::date AS local_date,
       extract(hour FROM c.hour_utc AT TIME ZONE 'Europe/Istanbul')::int AS local_hour,
       c.hour_utc, c.coverage,
       count(e.flightid) FILTER (WHERE e.kind = 'DEP')::int AS dep,
       count(e.flightid) FILTER (WHERE e.kind = 'ARR')::int AS arr
FROM r2.coverage c
CROSS JOIN (VALUES ('LTFM'), ('LTFJ')) a(ident)
LEFT JOIN r2.events e ON e.source = c.source AND e.ident = a.ident
     AND date_trunc('hour', e.t_event, 'UTC') = c.hour_utc
GROUP BY 1, 2, 3, 4, 5, 6;

SELECT source, ident, kind, count(*) FROM r2.events GROUP BY 1,2,3 ORDER BY 1,2,3;
