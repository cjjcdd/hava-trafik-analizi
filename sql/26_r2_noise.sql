-- Noise-exposure indicator (H4, book Sect. 5.1.7 extended): which districts are overflown by departing and
-- arriving aircraft at low altitude. This counts overflights and time; it does NOT model sound levels.
--   * flights classified as DEP/ARR at LTFM or LTFJ (r2.events), 25 min after take-off / before landing
--   * only the part below H = 1000 m or 2000 m above FIELD elevation (geometric altitude; local terrain and
--     the ~37 m geoid undulation are not corrected)
--   * only reliably sampled time (<= 60 s gaps, kinematically consistent) in quality_ok hours
--   * periods of Directive 2002/49/EC (default hours): day 07-19, evening 19-23, night 23-07 local time
DROP TABLE IF EXISTS r2.noise_low CASCADE;
CREATE TABLE r2.noise_low AS
WITH bad AS (
  SELECT source, spanUnion(span(hour_utc, hour_utc + interval '1 hour')) AS t
  FROM r2.coverage WHERE NOT quality_ok GROUP BY source),
w AS (
  SELECT e.source, e.flightid, e.ident, e.kind, e.elev_m,
         CASE e.kind WHEN 'DEP' THEN span(e.t_in - interval '1 minute', e.t_in + interval '25 minutes')
                     ELSE span(e.t_out - interval '25 minutes', e.t_out + interval '1 minute') END AS win
  FROM r2.events e),
low AS (
  SELECT w.*, h.h_m,
    atTime(f.trip,
      getTime(atValues(atTime(f.geoalt, w.win), span(-1000.0::float, w.elev_m + h.h_m, true, false)))
      * f.reliable) AS lowtrip,
    f.geoalt
  FROM w JOIN r2.flights f USING (flightid) CROSS JOIN (VALUES (1000.0::float), (2000.0::float)) h(h_m)
  WHERE atTime(f.geoalt, w.win) IS NOT NULL),
low2 AS (
  SELECT l.source, l.flightid, l.ident, l.kind, l.elev_m, l.h_m, l.geoalt,
         CASE WHEN b.t IS NULL THEN l.lowtrip ELSE minusTime(l.lowtrip, b.t) END AS lowtrip
  FROM low l LEFT JOIN bad b USING (source) WHERE l.lowtrip IS NOT NULL)
SELECT * FROM low2 WHERE lowtrip IS NOT NULL;
ANALYZE r2.noise_low;

DROP TABLE IF EXISTS r2.noise_passes CASCADE;
CREATE TABLE r2.noise_passes AS
WITH p AS (
  SELECT l.*, d.id AS district_id, atGeometry(l.lowtrip, d.geom) AS pass
  FROM r2.noise_low l JOIN r2.districts d ON eIntersects(l.lowtrip, d.geom))
SELECT source, h_m, flightid, ident, kind, district_id,
       startTimestamp(pass) AS t_enter,
       extract(epoch FROM duration(pass)) AS seconds,
       minValue(atTime(geoalt, getTime(pass))) - elev_m AS min_agl_m,
       CASE WHEN extract(hour FROM startTimestamp(pass) AT TIME ZONE 'Europe/Istanbul') BETWEEN 7 AND 18 THEN 'day'
            WHEN extract(hour FROM startTimestamp(pass) AT TIME ZONE 'Europe/Istanbul') BETWEEN 19 AND 22 THEN 'evening'
            ELSE 'night' END AS period
FROM p WHERE pass IS NOT NULL;
CREATE INDEX ON r2.noise_passes(source, h_m, district_id);

-- Exposure grid (idea of the grid x time-window noise characterisation of Rovinelli et al., here WITHOUT any
-- acoustic model): seconds of flight below 1000 m above field elevation per 1 km cell and day period.
DROP TABLE IF EXISTS r2.noise_grid CASCADE;
CREATE TABLE r2.noise_grid AS
WITH s AS (
  SELECT source, flightid, ident, kind, spaceSplit(lowtrip, 1000.0) AS sp
  FROM r2.noise_low WHERE h_m = 1000),
c AS (
  SELECT source, flightid, ident, kind, round(ST_X((sp).point))::int AS cx, round(ST_Y((sp).point))::int AS cy,
         extract(epoch FROM duration((sp).tpoint)) AS seconds, startTimestamp((sp).tpoint) AS t
  FROM s)
SELECT row_number() OVER ()::int AS id, source,
       CASE WHEN extract(hour FROM t AT TIME ZONE 'Europe/Istanbul') BETWEEN 7 AND 18 THEN 'day'
            WHEN extract(hour FROM t AT TIME ZONE 'Europe/Istanbul') BETWEEN 19 AND 22 THEN 'evening'
            ELSE 'night' END AS period,
       cx, cy, count(DISTINCT (flightid, ident, kind))::int AS flights, sum(seconds) AS seconds,
       ST_MakeEnvelope(cx, cy, cx + 1000, cy + 1000, 32635)::geometry(Polygon, 32635) AS geom
FROM c GROUP BY source, 3, cx, cy;
ALTER TABLE r2.noise_grid ADD PRIMARY KEY (id);

-- observed (coverage-weighted) hours per source and period, to turn counts into rates
CREATE OR REPLACE VIEW r2.observed_hours AS
SELECT source,
  CASE WHEN extract(hour FROM hour_utc AT TIME ZONE 'Europe/Istanbul') BETWEEN 7 AND 18 THEN 'day'
       WHEN extract(hour FROM hour_utc AT TIME ZONE 'Europe/Istanbul') BETWEEN 19 AND 22 THEN 'evening'
       ELSE 'night' END AS period,
  sum(coverage) AS hours
FROM r2.coverage WHERE quality_ok GROUP BY 1, 2;

DROP TABLE IF EXISTS r2.noise_district CASCADE;
CREATE TABLE r2.noise_district AS
WITH o AS (SELECT source, sum(hours) AS hours,
             sum(hours) FILTER (WHERE period = 'day') AS h_day, sum(hours) FILTER (WHERE period = 'evening') AS h_eve,
             sum(hours) FILTER (WHERE period = 'night') AS h_night
           FROM r2.observed_hours GROUP BY source),
a AS (
  SELECT source, h_m, district_id,
         count(DISTINCT (flightid, ident, kind))::int AS flights,
         count(DISTINCT (flightid, ident)) FILTER (WHERE kind = 'DEP')::int AS dep,
         count(DISTINCT (flightid, ident)) FILTER (WHERE kind = 'ARR')::int AS arr,
         count(DISTINCT (flightid, ident, kind)) FILTER (WHERE period = 'day')::int AS day,
         count(DISTINCT (flightid, ident, kind)) FILTER (WHERE period = 'evening')::int AS evening,
         count(DISTINCT (flightid, ident, kind)) FILTER (WHERE period = 'night')::int AS night,
         sum(seconds) / 60.0 AS minutes, min(min_agl_m) AS min_agl_m,
         percentile_cont(0.5) WITHIN GROUP (ORDER BY min_agl_m) AS median_agl_m
  FROM r2.noise_passes GROUP BY 1, 2, 3)
SELECT row_number() OVER ()::int AS id, a.*, d.name, d.province, d.area_km2,
       a.flights / o.hours AS flights_per_hour,
       a.day / nullif(o.h_day, 0) AS day_per_hour, a.evening / nullif(o.h_eve, 0) AS evening_per_hour,
       a.night / nullif(o.h_night, 0) AS night_per_hour,
       d.geom::geometry(MultiPolygon, 32635) AS geom
FROM a JOIN r2.districts d ON d.id = a.district_id JOIN o ON o.source = a.source;
ALTER TABLE r2.noise_district ADD PRIMARY KEY (id);

SELECT source, h_m, name, province, flights, dep, arr, day, evening, night, round(minutes::numeric) AS minutes,
       round(median_agl_m) AS med_agl
FROM (SELECT *, row_number() OVER (PARTITION BY source, h_m ORDER BY flights DESC) AS rn FROM r2.noise_district) s
WHERE rn <= 10 ORDER BY source, h_m, flights DESC;
SELECT * FROM r2.observed_hours ORDER BY 1, 2;
