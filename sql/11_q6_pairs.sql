-- Q6 (mobility-based): route pairs that CROSS on the map but are never close once time is added.
-- Pre-filters (book 5.1.6 warns about cost): overlapping validity time, GiST bbox overlap on trajectories,
-- ST_Intersects of the 2D routes; only then the temporal distance via nearestApproach*.
DROP TABLE IF EXISTS TrajIst;
CREATE TEMP TABLE TrajIst AS
SELECT FlightId, ICAO24, CallSign, T0, T1, Flight, trajectory(Flight) AS traj FROM FlightsIst;
CREATE INDEX ON TrajIst USING gist(traj);
ANALYZE TrajIst;

DROP TABLE IF EXISTS CrossPairs;
CREATE TABLE CrossPairs AS
WITH cand AS (
  SELECT a.FlightId AS fa, b.FlightId AS fb, a.CallSign AS csa, b.CallSign AS csb, a.Flight AS A, b.Flight AS B,
         ST_Intersection(a.traj, b.traj) AS x,
         extract(epoch FROM least(a.T1, b.T1) - greatest(a.T0, b.T0)) AS overlap_s
  FROM TrajIst a JOIN TrajIst b ON a.FlightId < b.FlightId AND a.traj && b.traj
  WHERE a.ICAO24 <> b.ICAO24 AND a.T0 < b.T1 AND b.T0 < a.T1 AND ST_Intersects(a.traj, b.traj)),
pt AS (SELECT *, CASE WHEN GeometryType(x) = 'POINT' THEN x END AS xp FROM cand)
SELECT fa, fb, csa, csb, overlap_s,
  nearestApproachDistance(A, B) AS mind_m,
  getTimestamp(nearestApproachInstant(A, B)) AS t_mind,
  ST_X(xp) AS x_x, ST_Y(xp) AS x_y,
  CASE WHEN xp IS NOT NULL THEN getTimestamp(nearestApproachInstant(A, xp)) END AS t_a_at_x,
  CASE WHEN xp IS NOT NULL THEN getTimestamp(nearestApproachInstant(B, xp)) END AS t_b_at_x
FROM pt;
ALTER TABLE CrossPairs ADD COLUMN dt_cross_s float;
UPDATE CrossPairs SET dt_cross_s = abs(extract(epoch FROM t_a_at_x - t_b_at_x));
SELECT count(*) pairs, count(*) filter (where dt_cross_s is not null) single_point, count(*) filter (where mind_m>10000) far10km FROM CrossPairs;
SELECT fa, fb, csa, csb, round(overlap_s/60) ov_min, round(mind_m) mind, round(dt_cross_s/60) dt_min FROM CrossPairs
 WHERE mind_m > 10000 AND dt_cross_s > 600 AND overlap_s > 900 ORDER BY dt_cross_s DESC LIMIT 6;
