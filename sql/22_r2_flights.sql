-- Report 2 pipeline, step 3: cleaned points -> temporal types, built directly in EPSG:32635 (metres).
-- Differences from Report 1 (03_temporal.sql + 04_istanbul.sql):
--   * tgeompoint from the start (no geography stage, no later transform());
--   * every instant is stamped with the POSITION time (tpos), not the state-vector time;
--   * grouping key is (source, icao24), so the 2022 and 2026 data never merge;
--   * barometric altitude is kept (vertical separation is defined on pressure altitude);
--   * `reliable` = union of the sample intervals that are (i) at most 60 s long (longer stretches are
--     interpolated) and (ii) kinematically consistent: |displacement - mean reported speed x dt| <= 500 m.
-- Gap splitting uses MobilityDB's ...SeqSetGaps constructors (book Sect. 10.2.1); the split by call sign
-- follows book Sect. 5.1.4 (unnest of the temporal text).
-- The call sign is only valid INSIDE a continuously tracked stretch (no gap > 10 min). Positions at the start of
-- a stretch that arrive before the first call sign take that stretch's first call sign, never the one of the
-- aircraft's previous flight (carrying it over split a departure in two and counted it twice).
-- Stretches without any call sign are not turned into flights.
DROP TABLE IF EXISTS r2.airborne CASCADE;
CREATE TABLE r2.airborne AS
WITH k AS (
  SELECT source, icao24, tpos, geom, velocity, vertrate, geoaltitude, baroaltitude, callsign,
         COALESCE(tpos - lag(tpos) OVER (PARTITION BY source, icao24 ORDER BY tpos) > interval '10 minutes', true) AS newseg
  FROM r2.points WHERE reason IS NULL AND NOT onground),
s AS (SELECT k.*, count(*) FILTER (WHERE newseg) OVER (PARTITION BY source, icao24 ORDER BY tpos) AS seg FROM k),
n AS (SELECT s.*, count(callsign) OVER (PARTITION BY source, icao24, seg ORDER BY tpos) AS ncs FROM s)
SELECT source, icao24, tpos, geom, velocity, vertrate, geoaltitude, baroaltitude, seg,
       COALESCE(max(callsign) OVER (PARTITION BY source, icao24, seg, ncs),             -- hold the last value
                (array_agg(callsign) FILTER (WHERE callsign IS NOT NULL)                -- or the stretch's first
                   OVER (PARTITION BY source, icao24, seg ORDER BY tpos
                         ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING))[1]) AS callsign
FROM n;
CREATE INDEX ON r2.airborne(source, icao24, tpos);
ANALYZE r2.airborne;

-- Segment check (every pair of consecutive airborne positions of one aircraft).
DROP TABLE IF EXISTS r2.segments CASCADE;
CREATE TABLE r2.segments AS
WITH k AS (
  SELECT source, icao24, tpos AS t1, geom AS g1, velocity AS v1,
         lag(tpos) OVER w AS t0, lag(geom) OVER w AS g0, lag(velocity) OVER w AS v0
  FROM r2.points WHERE reason IS NULL AND NOT onground
  WINDOW w AS (PARTITION BY source, icao24 ORDER BY tpos))
SELECT source, icao24, t0, t1, extract(epoch FROM t1 - t0) AS dt_s, ST_Distance(g0, g1) AS dist_m,
       ST_Distance(g0, g1) - 0.5 * (v0 + v1) * extract(epoch FROM t1 - t0) AS kin_err_m
FROM k WHERE t0 IS NOT NULL AND t1 > t0 AND t1 - t0 <= interval '10 minutes';
CREATE INDEX ON r2.segments(source, icao24);
ANALYZE r2.segments;

DROP TABLE IF EXISTS r2.flightsday CASCADE;
CREATE TABLE r2.flightsday AS
SELECT source, icao24,
  tgeompointSeqSetGaps(array_agg(tgeompoint(geom, tpos) ORDER BY tpos), interval '10 minutes') AS trip,
  tfloatSeqSetGaps(array_agg(tfloat(velocity, tpos) ORDER BY tpos) FILTER (WHERE velocity IS NOT NULL), interval '10 minutes') AS velocity,
  tfloatSeqSetGaps(array_agg(tfloat(vertrate, tpos) ORDER BY tpos) FILTER (WHERE vertrate IS NOT NULL), interval '10 minutes') AS vrate,
  tfloatSeqSetGaps(array_agg(tfloat(geoaltitude, tpos) ORDER BY tpos) FILTER (WHERE geoaltitude IS NOT NULL), interval '10 minutes') AS geoalt,
  tfloatSeqSetGaps(array_agg(tfloat(baroaltitude, tpos) ORDER BY tpos) FILTER (WHERE baroaltitude IS NOT NULL), interval '10 minutes') AS baroalt,
  ttextSeqSetGaps(array_agg(ttext(callsign, tpos) ORDER BY tpos) FILTER (WHERE callsign IS NOT NULL),
                  interval '10 minutes') AS callsign,
  NULL::tstzspanset AS reliable
FROM r2.airborne
GROUP BY source, icao24;

UPDATE r2.flightsday d SET reliable = s.reliable
FROM (SELECT source, icao24, spanUnion(span(t0, t1, true, true)) AS reliable
      FROM r2.segments WHERE dt_s <= 60 AND (kin_err_m IS NULL OR abs(kin_err_m) <= 500)
      GROUP BY source, icao24) s
WHERE (d.source, d.icao24) = (s.source, s.icao24);

-- One row per continuous flight segment: the core table of the database design.
DROP TABLE IF EXISTS r2.flights CASCADE;
CREATE TABLE r2.flights AS
WITH cs AS (
  SELECT d.source, d.icao24, (rec).value AS callsign, atTime(d.trip, (rec).time) AS trip,
         d.velocity, d.vrate, d.geoalt, d.baroalt, d.reliable
  FROM (SELECT f.*, unnest(f.callsign) AS rec FROM r2.flightsday f) d),
sq AS (
  SELECT source, icao24, callsign, unnest(sequences(trip)) AS trip, velocity, vrate, geoalt, baroalt, reliable
  FROM cs WHERE trip IS NOT NULL),
f AS (
  SELECT row_number() OVER (ORDER BY source, startTimestamp(trip), icao24)::int AS flightid, sq.*,
         trajectory(trip) AS traj
  FROM sq)
SELECT flightid, source, icao24, callsign,
  CASE WHEN callsign ~ '^[A-Z]{3}[0-9]{1,4}[A-Z]{0,2}$' THEN left(callsign, 3) END AS airline,
  'U' || lpad(flightid::text, 5, '0') AS anon_id,
  trip,
  atTime(velocity, timeSpan(trip)) AS velocity,
  atTime(vrate,    timeSpan(trip)) AS vrate,
  atTime(geoalt,   timeSpan(trip)) AS geoalt,
  atTime(baroalt,  timeSpan(trip)) AS baroalt,
  reliable * timeSpan(trip) AS reliable,
  startTimestamp(trip) AS t0, endTimestamp(trip) AS t1, numInstants(trip) AS npts,
  (ST_GeometryType(traj) = 'ST_LineString' AND ST_Intersects(traj, a.box)) AS in_box,
  length(trip) AS length_m,
  traj
FROM f CROSS JOIN r2.study_area a;
ALTER TABLE r2.flights ADD PRIMARY KEY (flightid);
CREATE INDEX flights_trip_gist ON r2.flights USING gist(trip);
CREATE INDEX flights_traj_gist ON r2.flights USING gist(traj);
CREATE INDEX flights_source_ix ON r2.flights(source, t0);
ANALYZE r2.flights;

-- Observation coverage per clock hour: number of distinct polls received / polls expected.
-- Needed because the live collector runs on a laptop: a missing hour is NOT an hour without traffic.
DROP TABLE IF EXISTS r2.coverage CASCADE;
-- quality_ok: at most 10 % of the airborne sample intervals of that hour are kinematically inconsistent.
CREATE TABLE r2.coverage AS
WITH c AS (
  SELECT source, date_trunc('hour', to_timestamp(et), 'UTC') AS hour_utc, count(DISTINCT et)::int AS polls,
         CASE source WHEN 'weekly' THEN 360 ELSE 120 END AS expected,
         least(1.0, count(DISTINCT et)::float / CASE source WHEN 'weekly' THEN 360 ELSE 120 END) AS coverage
  FROM r2.raw GROUP BY 1, 2),
q AS (
  SELECT source, date_trunc('hour', t1, 'UTC') AS hour_utc,
         avg((abs(kin_err_m) > 500)::int)::float AS inconsistent_share,
         percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(kin_err_m)) AS med_abs_err_m
  FROM r2.segments WHERE dt_s <= 60 AND kin_err_m IS NOT NULL GROUP BY 1, 2)
SELECT c.*, q.inconsistent_share, q.med_abs_err_m,
       COALESCE(q.inconsistent_share <= 0.10, true) AS quality_ok
FROM c LEFT JOIN q USING (source, hour_utc);
ALTER TABLE r2.coverage ADD PRIMARY KEY (source, hour_utc);

SELECT source, count(*) AS flights, count(*) FILTER (WHERE in_box) AS in_box, count(DISTINCT icao24) AS aircraft,
       sum(npts) AS instants, round((sum(length_m) / 1000)::numeric) AS km, min(t0), max(t1)
FROM r2.flights GROUP BY source ORDER BY source;
SELECT source, count(*) FILTER (WHERE NOT quality_ok) AS bad_quality_hours,
       count(*) AS hours, count(*) FILTER (WHERE coverage >= 0.8) AS hours_ge80,
       count(DISTINCT (hour_utc AT TIME ZONE 'Europe/Istanbul')::date) AS local_days
FROM r2.coverage GROUP BY source;
