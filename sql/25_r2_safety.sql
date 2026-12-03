-- Safety analysis (H3): periods in which two aircraft are simultaneously closer than a horizontal AND a
-- vertical threshold, using MobilityDB's spatiotemporal proximity operators (advisor: eDwithin / tDwithin).
-- Reference minima: ICAO Doc 4444 (16th ed.) 8.7.3.1: 9.3 km (5.0 NM) with ATS surveillance, 8.7.3.2 a: may be
-- reduced to 5.6 km (3.0 NM); 5.3.2: vertical 300 m (1000 ft) below FL290 / FL410 (RVSM).
-- Vertical separation uses BAROMETRIC altitude (the pressure reference ATC separation is defined on).
-- The results are CANDIDATE proximity events from crowd-sourced ADS-B, not violations: visual separation,
-- parallel-approach procedures and clearances are unknown.
--
-- Stage 1  candidate pairs: spatiotemporal bounding boxes (GiST on trip) then eDwithin (ever within 9.26 km)
DROP TABLE IF EXISTS r2.safety_pairs CASCADE;
CREATE TABLE r2.safety_pairs AS
SELECT a.source, a.flightid AS fa, b.flightid AS fb
FROM r2.flights a JOIN r2.flights b
  ON a.trip && expandSpace(b.trip, 9260.0)      -- boxes overlap in x, y AND time
 AND a.flightid < b.flightid
WHERE a.source = b.source AND a.icao24 <> b.icao24 AND a.in_box AND b.in_box
  AND eDwithin(a.trip, b.trip, 9260.0);
ANALYZE r2.safety_pairs;

-- Stage 2  per threshold set: time sets where  horizontal AND vertical AND both trajectories are sampled
DROP TABLE IF EXISTS r2.safety_threshold CASCADE;
CREATE TABLE r2.safety_threshold(thr text PRIMARY KEY, h_m float, v_m float, label_tr text);
INSERT INTO r2.safety_threshold VALUES
 ('H5_V300', 9260, 300, '5 NM ve 300 m'), ('H5_V245', 9260, 245, '5 NM ve 245 m (800 ft)'),
 ('H3_V300', 5560, 300, '3 NM ve 300 m'), ('H3_V245', 5560, 245, '3 NM ve 245 m (800 ft)');

DROP TABLE IF EXISTS r2.safety_events CASCADE;
CREATE TABLE r2.safety_events AS
WITH h AS (
  SELECT p.source, p.fa, p.fb, t.thr, t.v_m,
         whenTrue(tDwithin(a.trip, b.trip, t.h_m)) AS h_time,
         a.baroalt - b.baroalt AS dz, a.reliable * b.reliable AS both_sampled
  FROM r2.safety_pairs p
  JOIN r2.flights a ON a.flightid = p.fa
  JOIN r2.flights b ON b.flightid = p.fb
  CROSS JOIN r2.safety_threshold t),
v AS (
  SELECT source, fa, fb, thr, dz,
         h_time * getTime(atValues(dz, span(-v_m, v_m, false, false))) * both_sampled AS conflict
  FROM h WHERE h_time IS NOT NULL AND both_sampled IS NOT NULL AND dz IS NOT NULL),
s AS (SELECT source, fa, fb, thr, dz, unnest(spans(conflict)) AS period FROM v WHERE conflict IS NOT NULL),
d AS (
  SELECT s.*, extract(epoch FROM upper(period) - lower(period)) AS duration_s,
         -- both trips restricted to the CLOSED period: whenTrue() may return left- or right-open spans, and the
         -- closest instant often lies exactly on such a bound
         atTime(a.trip, span(lower(period), upper(period), true, true)) AS ra,
         atTime(b.trip, span(lower(period), upper(period), true, true)) AS rb, a.trip AS ta, b.trip AS tb,
         a.geoalt AS ga, b.geoalt AS gb, a.baroalt AS za, b.baroalt AS zb,
         a.callsign AS csa, b.callsign AS csb, a.anon_id AS ida, b.anon_id AS idb
  FROM s JOIN r2.flights a ON a.flightid = s.fa JOIN r2.flights b ON b.flightid = s.fb
  WHERE upper(period) - lower(period) >= interval '10 seconds'
    AND NOT EXISTS (SELECT 1 FROM r2.coverage c WHERE c.source = s.source AND NOT c.quality_ok
                    AND c.hour_utc = date_trunc('hour', lower(s.period), 'UTC'))),
m AS (SELECT d.*, nearestApproachDistance(ra, rb) AS h_min_m,
             getTimestamp(nearestApproachInstant(ra, rb)) AS t_min
      FROM d WHERE ra IS NOT NULL AND rb IS NOT NULL),
-- a trajectory split at a call-sign change ends on an EXCLUDED bound; step 1 ms inwards in that case
n AS (
  SELECT m.*, x.t AS t_eval
  FROM m CROSS JOIN LATERAL (
    SELECT t FROM (VALUES (m.t_min, 0), (m.t_min - interval '1 millisecond', 1),
                          (m.t_min + interval '1 millisecond', 2)) c(t, o)
    WHERE valueAtTimestamp(m.ta, c.t) IS NOT NULL AND valueAtTimestamp(m.tb, c.t) IS NOT NULL
      AND valueAtTimestamp(m.dz, c.t) IS NOT NULL
    ORDER BY o LIMIT 1) x)
SELECT row_number() OVER (ORDER BY source, thr, t_min, fa, fb)::int AS id, source, thr, fa, fb, ida, idb, csa, csb,
       lower(period) AS t_start, upper(period) AS t_end, duration_s, t_min, h_min_m,
       abs(valueAtTimestamp(dz, t_eval)) AS dz_m,
       -- height above sea level; barometric altitude where the geometric one is missing
       COALESCE(valueAtTimestamp(ga, t_eval), valueAtTimestamp(za, t_eval)) AS geoalt_a,
       COALESCE(valueAtTimestamp(gb, t_eval), valueAtTimestamp(zb, t_eval)) AS geoalt_b,
       valueAtTimestamp(ta, t_eval)::geometry(Point, 32635) AS pa,
       valueAtTimestamp(tb, t_eval)::geometry(Point, 32635) AS pb,
       NULL::text AS area,
       ST_MakeLine(valueAtTimestamp(ta, t_eval), valueAtTimestamp(tb, t_eval))::geometry(LineString, 32635) AS link,
       period
FROM n;
ALTER TABLE r2.safety_events ADD PRIMARY KEY (id);

-- Classification of the location: 'terminal' = at the closest instant one of the aircraft is within 40 km of
-- LTFM or LTFJ and below 3000 m (arrival/departure sequencing, parallel runways); otherwise 'airspace'.
-- 'suspect' = practically co-located (< 100 m horizontally and < 30 m vertically): duplicate or faulty reports.
UPDATE r2.safety_events e SET area =
  CASE WHEN e.h_min_m < 100 AND e.dz_m < 30 THEN 'suspect'
       WHEN EXISTS (SELECT 1 FROM public.airportzone z
                    WHERE (ST_DWithin(e.pa, z.pt, 40000) AND e.geoalt_a < 3000)
                       OR (ST_DWithin(e.pb, z.pt, 40000) AND e.geoalt_b < 3000)) THEN 'terminal'
       ELSE 'airspace' END;
CREATE INDEX ON r2.safety_events(source, thr, area);

-- every event must have a closest instant with both positions and altitudes
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM r2.safety_events WHERE t_min IS NULL OR pa IS NULL OR pb IS NULL
             OR geoalt_a IS NULL OR geoalt_b IS NULL OR dz_m IS NULL) THEN
    RAISE EXCEPTION 'safety_events: incomplete closest-instant attributes';
  END IF;
END $$;

SELECT source, count(*) AS candidate_pairs FROM r2.safety_pairs GROUP BY 1 ORDER BY 1;
SELECT source, thr, area, count(*) AS events, count(DISTINCT (fa, fb)) AS pairs,
       round(avg(duration_s)) AS mean_s, round(min(h_min_m)) AS min_h_m
FROM r2.safety_events GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
