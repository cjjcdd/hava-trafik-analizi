-- Report 2 pipeline, step 1: schema, live-data staging table, metric study area, unified raw view.
-- Everything new lives in schema r2; the Report 1 tables in schema public are never modified.
CREATE SCHEMA IF NOT EXISTS r2;

CREATE TABLE IF NOT EXISTS r2.liveinput(
  time bigint, icao24 text, lat float, lon float, velocity float, heading float, vertrate float,
  callsign text, onground boolean, alert boolean, spi boolean, squawk text,
  baroaltitude float, geoaltitude float, lastposupdate float, lastcontact float, request_time timestamptz);
CREATE TABLE IF NOT EXISTS r2.live_load_log(part text, rows_in_file bigint, rows_loaded bigint, rows_malformed bigint);
CREATE TABLE IF NOT EXISTS r2.live_meta(cutoff timestamptz, only_row boolean PRIMARY KEY DEFAULT true CHECK (only_row));

-- Study area in metres (EPSG:32635).
-- box      : the geographic analysis box 40.3-41.9 N, 27.5-30.5 E, edges densified before projection so that
--            the projected polygon follows the parallels/meridians.
-- buffered : box + 10 km. Rationale: the buffer must be at least the distance an airliner covers between two
--            samples (~300 m/s x 30 s = 9 km), so that boundary crossings are interpolated, not extrapolated.
DROP TABLE IF EXISTS r2.study_area CASCADE;
CREATE TABLE r2.study_area AS
WITH b AS (SELECT ST_Transform(ST_Segmentize(ST_MakeEnvelope(27.5, 40.3, 30.5, 41.9, 4326), 0.01), 32635) AS box)
SELECT 1 AS id, box::geometry(Polygon, 32635) AS box, 10000.0::float AS buffer_m,
       ST_Buffer(box, 10000.0)::geometry(Polygon, 32635) AS buffered FROM b;

-- Both sources with identical column names. source = 'weekly' (2022-06-27, 10 s) | 'live' (Nov 2026, 30 s).
CREATE OR REPLACE VIEW r2.raw AS
SELECT 'weekly'::text AS source, et, lower(icao24)::text AS icao24, lat, lon, velocity, heading, vertrate,
       nullif(btrim(callsign), '')::text AS callsign, onground, squawk,
       baroaltitude::float AS baroaltitude, geoaltitude::float AS geoaltitude,
       lastposupdate::float AS lastposupdate, lastcontact::float AS lastcontact
FROM public.flightsinput WHERE source = 'weekly'
UNION ALL
SELECT 'live', l.time, lower(l.icao24), l.lat, l.lon, l.velocity, l.heading, l.vertrate,
       nullif(btrim(l.callsign), ''), l.onground, l.squawk, l.baroaltitude, l.geoaltitude,
       l.lastposupdate, l.lastcontact
FROM r2.liveinput l, r2.live_meta m WHERE l.time < extract(epoch FROM m.cutoff);
