-- Closest Point of Approach (CPA) of the candidate pairs: the MobilityDB operator  a.trip |=| b.trip  against
--   (1) minValue(atMin(a.trip <-> b.trip))        temporal distance, then its minimum
--   (2) nearestApproachDistance(a.trip, b.trip)  (the function behind |=|: pg_operator.oprcode)
--   (3) PostGIS ST_DistanceCPA on LINESTRING M trajectories (independent implementation, M = epoch seconds)
--   (4) the value stored by the safety analysis (r2.safety_events.h_min_m)
-- Only NEW objects are created here (r2.linem, r2.cpa_pairs, r2.cpa_events); r2.flights and r2.safety_events are
-- read only.  CPA = horizontal distance in metres (EPSG:32635); the vertical separation is a separate column.

-- trip -> LINESTRING M (M = seconds since the epoch), the trajectory form PostGIS' CPA functions expect
CREATE OR REPLACE FUNCTION r2.linem(t tgeompoint) RETURNS geometry LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN count(*) >= 2 THEN
           ST_SetSRID(ST_MakeLine(ST_MakePointM(ST_X(getValue(i)), ST_Y(getValue(i)),
                                                extract(epoch FROM getTimestamp(i))) ORDER BY getTimestamp(i)), 32635) END
  FROM unnest(instants(t)) i $$;

-- (A) pair level: whole common lifetime of the two trajectories, every candidate pair of the safety analysis
DROP TABLE IF EXISTS r2.cpa_pairs CASCADE;
CREATE TABLE r2.cpa_pairs AS
WITH fl AS MATERIALIZED (
  SELECT f.flightid, f.trip, r2.linem(f.trip) AS lm
  FROM r2.flights f WHERE f.flightid IN (SELECT fa FROM r2.safety_pairs UNION SELECT fb FROM r2.safety_pairs))
SELECT p.source, p.fa, p.fb,
       a.trip |=| b.trip                                      AS cpa_op_m,
       minValue(atMin(a.trip <-> b.trip))                      AS cpa_atmin_m,
       nearestApproachDistance(a.trip, b.trip)                 AS cpa_nad_m,
       NULLIF(ST_DistanceCPA(a.lm, b.lm), -1)                  AS cpa_postgis_m,
       getTimestamp(nearestApproachInstant(a.trip, b.trip))    AS t_cpa
FROM r2.safety_pairs p JOIN fl a ON a.flightid = p.fa JOIN fl b ON b.flightid = p.fb;
ALTER TABLE r2.cpa_pairs ADD PRIMARY KEY (source, fa, fb);

-- (B) event level: both trajectories restricted to the closed event period, as in the safety analysis
DROP TABLE IF EXISTS r2.cpa_events CASCADE;
CREATE TABLE r2.cpa_events AS
WITH e AS (
  SELECT s.id, s.source, s.thr, s.area, s.fa, s.fb, s.ida, s.idb, s.t_start, s.t_end, s.duration_s,
         s.t_min AS t_cpa_stored, s.h_min_m AS cpa_stored_m, s.dz_m,
         atTime(a.trip, span(lower(s.period), upper(s.period), true, true)) AS ra,
         atTime(b.trip, span(lower(s.period), upper(s.period), true, true)) AS rb
  FROM r2.safety_events s JOIN r2.flights a ON a.flightid = s.fa JOIN r2.flights b ON b.flightid = s.fb)
SELECT id, source, thr, area, fa, fb, ida, idb, t_start, t_end, duration_s, dz_m, cpa_stored_m, t_cpa_stored,
       ra |=| rb                                          AS cpa_op_m,
       minValue(atMin(ra <-> rb))                         AS cpa_atmin_m,
       NULLIF(ST_DistanceCPA(r2.linem(ra), r2.linem(rb)), -1) AS cpa_postgis_m,
       getTimestamp(nearestApproachInstant(ra, rb))       AS t_cpa,
       shortestLine(ra, rb)                               AS cpa_line
FROM e;
ALTER TABLE r2.cpa_events ADD PRIMARY KEY (id);

-- (C) summary: n, largest absolute difference (m) and number of values differing by more than 1 cm
CREATE OR REPLACE VIEW r2.cpa_summary AS
SELECT 'çift (tüm ömür)' AS katman, source, 'cpa_op vs atMin' AS karsilastirma, count(*) AS n,
       max(abs(cpa_op_m - cpa_atmin_m)) AS maks_fark_m, count(*) FILTER (WHERE abs(cpa_op_m - cpa_atmin_m) > 0.01) AS farkli
FROM r2.cpa_pairs GROUP BY source
UNION ALL SELECT 'çift (tüm ömür)', source, 'cpa_op vs nearestApproachDistance', count(*),
       max(abs(cpa_op_m - cpa_nad_m)), count(*) FILTER (WHERE abs(cpa_op_m - cpa_nad_m) > 0.01) FROM r2.cpa_pairs GROUP BY source
UNION ALL SELECT 'çift (tüm ömür)', source, 'cpa_op vs PostGIS', count(*) FILTER (WHERE cpa_postgis_m IS NOT NULL),
       max(abs(cpa_op_m - cpa_postgis_m)), count(*) FILTER (WHERE abs(cpa_op_m - cpa_postgis_m) > 0.01) FROM r2.cpa_pairs GROUP BY source
UNION ALL SELECT 'olay (olay süresi)', source, 'cpa_op vs saklanan h_min', count(*),
       max(abs(cpa_op_m - cpa_stored_m)), count(*) FILTER (WHERE abs(cpa_op_m - cpa_stored_m) > 0.01) FROM r2.cpa_events GROUP BY source
UNION ALL SELECT 'olay (olay süresi)', source, 'cpa_op vs atMin', count(*),
       max(abs(cpa_op_m - cpa_atmin_m)), count(*) FILTER (WHERE abs(cpa_op_m - cpa_atmin_m) > 0.01) FROM r2.cpa_events GROUP BY source
UNION ALL SELECT 'olay (olay süresi)', source, 'cpa_op vs PostGIS', count(*) FILTER (WHERE cpa_postgis_m IS NOT NULL),
       max(abs(cpa_op_m - cpa_postgis_m)), count(*) FILTER (WHERE abs(cpa_op_m - cpa_postgis_m) > 0.01) FROM r2.cpa_events GROUP BY source;

-- (D) time series for the interface: both aircraft every 10 s from 2 min before to 2 min after the event
-- (2022 day only; barometric altitude difference as the vertical separation)
DROP TABLE IF EXISTS r2.cpa_series CASCADE;
CREATE TABLE r2.cpa_series AS
WITH ev AS (SELECT s.id, s.fa, s.fb, s.t_start, s.t_end FROM r2.safety_events s
            WHERE s.source = 'weekly' AND s.thr IN ('H5_V245', 'H3_V245')),
g AS (SELECT ev.id, ev.fa, ev.fb, t FROM ev,
        generate_series(ev.t_start - interval '120 seconds', ev.t_end + interval '120 seconds', interval '10 seconds') t),
p AS (SELECT g.id, g.t, valueAtTimestamp(a.trip, g.t) pa, valueAtTimestamp(b.trip, g.t) pb,
             valueAtTimestamp(a.baroalt, g.t) za, valueAtTimestamp(b.baroalt, g.t) zb
      FROM g JOIN r2.flights a ON a.flightid = g.fa JOIN r2.flights b ON b.flightid = g.fb)
SELECT id, t, ST_X(ST_Transform(pa::geometry, 4326)) ax, ST_Y(ST_Transform(pa::geometry, 4326)) ay,
       ST_X(ST_Transform(pb::geometry, 4326)) bx, ST_Y(ST_Transform(pb::geometry, 4326)) by,
       ST_Distance(pa::geometry, pb::geometry) h_m, abs(za - zb) dz_m
FROM p WHERE pa IS NOT NULL OR pb IS NOT NULL;
CREATE INDEX ON r2.cpa_series(id, t);

-- (E) QGIS layers (schema qgis): CPA link per event and the two trajectories restricted to the event window ±2 min
DROP TABLE IF EXISTS qgis.cpa_links CASCADE;
CREATE TABLE qgis.cpa_links AS
SELECT c.id, c.source AS kaynak, c.thr, c.area AS bolge, c.ida AS ucus_a, c.idb AS ucus_b,
       round(c.cpa_op_m::numeric) AS cpa_m, round(c.dz_m::numeric) AS dusey_m, round(c.duration_s::numeric) AS sure_s,
       (c.t_cpa AT TIME ZONE 'Europe/Istanbul') AS cpa_an,
       ST_SetSRID(c.cpa_line::geometry, 32635)::geometry(LineString, 32635) AS geom
FROM r2.cpa_events c WHERE GeometryType(c.cpa_line::geometry) = 'LINESTRING';
ALTER TABLE qgis.cpa_links ADD PRIMARY KEY (id);
CREATE INDEX ON qgis.cpa_links USING gist(geom);

DROP TABLE IF EXISTS qgis.cpa_tracks CASCADE;
CREATE TABLE qgis.cpa_tracks AS
WITH e AS (SELECT s.id, s.source, s.thr, s.fa, s.fb, s.ida, s.idb, s.t_start - interval '2 minutes' t0, s.t_end + interval '2 minutes' t1 FROM r2.safety_events s)
SELECT row_number() OVER ()::int AS id, e.id AS olay_id, e.source AS kaynak, e.thr, x.rol, x.ucus,
       ST_SetSRID(trajectory(atTime(x.trip, span(e.t0, e.t1, true, true)))::geometry, 32635)::geometry(LineString, 32635) AS geom
FROM e CROSS JOIN LATERAL (
  SELECT 'A' rol, e.ida ucus, trip FROM r2.flights WHERE flightid = e.fa
  UNION ALL SELECT 'B', e.idb, trip FROM r2.flights WHERE flightid = e.fb) x
WHERE GeometryType(trajectory(atTime(x.trip, span(e.t0, e.t1, true, true)))::geometry) = 'LINESTRING';
ALTER TABLE qgis.cpa_tracks ADD PRIMARY KEY (id);
CREATE INDEX ON qgis.cpa_tracks USING gist(geom);
SELECT (SELECT count(*) FROM qgis.cpa_links) links, (SELECT count(*) FROM qgis.cpa_tracks) tracks;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hava_qgis') THEN
    GRANT SELECT ON qgis.cpa_links, qgis.cpa_tracks TO hava_qgis;
  END IF;
END $$;
