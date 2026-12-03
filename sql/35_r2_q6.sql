-- Q6 on the metric pipeline (schema r2, 27 June 2022): pairs whose 2-D routes cross while both are airborne,
-- and how close they really get once time is added. Same filters as the Report 1 query (sql/11_q6_pairs.sql):
-- route bounding boxes overlap (GiST on traj), different aircraft, open time overlap, ST_Intersects.
DROP TABLE IF EXISTS r2.q6_pairs CASCADE;
CREATE TABLE r2.q6_pairs AS
WITH cand AS MATERIALIZED (
  SELECT a.flightid AS fa, b.flightid AS fb, a.trip AS ta, b.trip AS tb,
         ST_Intersection(a.traj, b.traj) AS x,
         extract(epoch FROM least(a.t1, b.t1) - greatest(a.t0, b.t0)) AS overlap_s
  FROM r2.flights a JOIN r2.flights b ON a.flightid < b.flightid AND a.traj && b.traj
  WHERE a.source = 'weekly' AND a.in_box AND b.source = 'weekly' AND b.in_box
    AND a.icao24 <> b.icao24 AND a.t0 < b.t1 AND b.t0 < a.t1 AND ST_Intersects(a.traj, b.traj)),
pt AS (SELECT *, CASE WHEN GeometryType(x) = 'POINT' THEN x END AS xp FROM cand)
SELECT fa, fb, overlap_s,
       nearestApproachDistance(ta, tb) AS mind_m,
       getTimestamp(nearestApproachInstant(ta, tb)) AS t_mind,
       ST_X(xp) AS x_x, ST_Y(xp) AS x_y,
       CASE WHEN xp IS NOT NULL THEN getTimestamp(nearestApproachInstant(ta, xp)) END AS t_a_at_x,
       CASE WHEN xp IS NOT NULL THEN getTimestamp(nearestApproachInstant(tb, xp)) END AS t_b_at_x
FROM pt;
ALTER TABLE r2.q6_pairs ADD COLUMN dt_cross_s float;
UPDATE r2.q6_pairs SET dt_cross_s = abs(extract(epoch FROM t_a_at_x - t_b_at_x));

-- Example pairs. First the three pairs of Report 1, found again in the metric pipeline (same aircraft, same call
-- sign, largest time overlap) and kept only if they still pass the filters above. Flight ids are looked up, never
-- typed in, because they change on every rebuild.
DROP TABLE IF EXISTS r2.q6_examples CASCADE;
CREATE TABLE r2.q6_examples AS
WITH old(k, old_a, old_b) AS (VALUES (1, 380, 392), (2, 2035, 2089), (3, 1681, 1728)),
map AS (
  SELECT DISTINCT ON (p.FlightId) p.FlightId AS old_id, f.flightid AS new_id
  FROM public.FlightsIst p JOIN r2.flights f
    ON f.source = 'weekly' AND f.in_box AND lower(f.icao24) = lower(p.ICAO24)
   AND trim(f.callsign) = trim(p.CallSign) AND f.t0 < p.T1 AND p.T0 < f.t1
  ORDER BY p.FlightId, least(p.T1, f.t1) - greatest(p.T0, f.t0) DESC)
SELECT o.k, q.fa, q.fb, true AS from_report1
FROM old o JOIN map a ON a.old_id = o.old_a JOIN map b ON b.old_id = o.old_b
JOIN r2.q6_pairs q ON q.fa = a.new_id AND q.fb = b.new_id;

-- A pair that no longer passes is replaced with the rule used in Report 1 for the "far apart" examples: farther
-- than 10 km, more than 15 min of common time, largest difference of the crossing times, no flight used twice.
-- In addition: both trajectories densely sampled at the closest approach and at the crossing; the closest approach
-- more than 1 min inside the common time window (at its edge the value is where the data end, not a minimum);
-- both call signs matched to an airline.
INSERT INTO r2.q6_examples
SELECT k.k, c.fa, c.fb, false
FROM (SELECT k FROM generate_series(1, 2) k WHERE k NOT IN (SELECT k FROM r2.q6_examples)) k
CROSS JOIN LATERAL (
  SELECT q.fa, q.fb
  FROM r2.q6_pairs q JOIN r2.flights a ON a.flightid = q.fa JOIN r2.flights b ON b.flightid = q.fb
  WHERE q.mind_m > 10000 AND q.overlap_s > 900 AND q.dt_cross_s IS NOT NULL
    AND q.t_mind <@ a.reliable AND q.t_mind <@ b.reliable
    AND q.t_a_at_x <@ a.reliable AND q.t_b_at_x <@ b.reliable
    AND q.t_mind > greatest(a.t0, b.t0) + interval '1 min' AND q.t_mind < least(a.t1, b.t1) - interval '1 min'
    AND a.airline IS NOT NULL AND b.airline IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM r2.q6_examples e WHERE q.fa IN (e.fa, e.fb) OR q.fb IN (e.fa, e.fb))
  ORDER BY q.dt_cross_s DESC, q.fa, q.fb LIMIT 1) c;

SELECT count(*) AS pairs, count(*) FILTER (WHERE mind_m > 10000) AS farther_than_10km,
       round(100.0 * count(*) FILTER (WHERE mind_m > 10000) / count(*), 1) AS pct,
       count(*) FILTER (WHERE mind_m IS NULL) AS no_distance,
       count(dt_cross_s) AS single_crossing_point
FROM r2.q6_pairs;
