-- Heat maps (advisor: spatial and temporal separately, plus spatio-temporal).
-- Unit of intensity: number of distinct flights. Cells 3 km x 3 km, time bins 1 h (book Sect. 8.5 / 10.3).
-- Trajectories are clipped to the analysis box first, so buffer parts do not enter the counts.
DROP TABLE IF EXISTS r2.heat_raw CASCADE;
CREATE TABLE r2.heat_raw AS
SELECT DISTINCT source, flightid,
       round(ST_X((st).point))::int AS cx, round(ST_Y((st).point))::int AS cy, (st).time AS hour_utc
FROM (SELECT f.source, f.flightid,
             spaceTimeSplit(atGeometry(f.trip, a.box), 3000.0, interval '1 hour') AS st
      FROM r2.flights f CROSS JOIN r2.study_area a
      WHERE f.in_box) s;
CREATE INDEX ON r2.heat_raw(source, cx, cy);
ANALYZE r2.heat_raw;

-- (1) spatial only: time aggregated away
DROP TABLE IF EXISTS r2.heat_spatial CASCADE;
CREATE TABLE r2.heat_spatial AS
SELECT row_number() OVER ()::int AS id, source, cx, cy, count(DISTINCT flightid)::int AS flights,
       ST_MakeEnvelope(cx, cy, cx + 3000, cy + 3000, 32635)::geometry(Polygon, 32635) AS geom
FROM r2.heat_raw GROUP BY source, cx, cy;
ALTER TABLE r2.heat_spatial ADD PRIMARY KEY (id);

-- (2) temporal only: space aggregated away (flights present in the box per local day and hour).
CREATE OR REPLACE VIEW r2.heat_temporal AS
SELECT c.source, (c.hour_utc AT TIME ZONE 'Europe/Istanbul')::date AS local_date,
       extract(hour FROM c.hour_utc AT TIME ZONE 'Europe/Istanbul')::int AS local_hour,
       c.coverage, count(DISTINCT h.flightid)::int AS flights
FROM r2.coverage c LEFT JOIN r2.heat_raw h ON h.source = c.source AND h.hour_utc = c.hour_utc
GROUP BY 1, 2, 3, 4;

-- (3) spatio-temporal: cell x local hour of day. For the multi-day live data the value is the MEAN number of
-- flights per observed hour (only hours with coverage >= 0.8 enter numerator and denominator).
DROP TABLE IF EXISTS r2.heat_st CASCADE;
CREATE TABLE r2.heat_st AS
WITH h AS (
  SELECT source, hour_utc, extract(hour FROM hour_utc AT TIME ZONE 'Europe/Istanbul')::int AS local_hour
  FROM r2.coverage WHERE coverage >= 0.8),
n AS (SELECT source, local_hour, count(*) AS hours_observed FROM h GROUP BY 1, 2),
v AS (
  SELECT r.source, h.local_hour, r.cx, r.cy, count(*) AS flight_hours
  FROM r2.heat_raw r JOIN h USING (source, hour_utc) GROUP BY 1, 2, 3, 4)
SELECT row_number() OVER ()::int AS id, v.source, v.local_hour, v.cx, v.cy,
       n.hours_observed::int, v.flight_hours::int,
       v.flight_hours::float / n.hours_observed AS mean_flights,
       -- representative timestamp for the QGIS temporal controller (one synthetic day)
       (timestamp '2026-11-01 00:00' + make_interval(hours => v.local_hour)) AS t_from,
       (timestamp '2026-11-01 00:00' + make_interval(hours => v.local_hour + 1)) AS t_to,
       ST_MakeEnvelope(v.cx, v.cy, v.cx + 3000, v.cy + 3000, 32635)::geometry(Polygon, 32635) AS geom
FROM v JOIN n USING (source, local_hour);
ALTER TABLE r2.heat_st ADD PRIMARY KEY (id);

SELECT source, count(*) AS cells, max(flights) AS max_flights FROM r2.heat_spatial GROUP BY 1 ORDER BY 1;
SELECT source, count(*) AS cell_hours, count(DISTINCT local_hour) AS hours_of_day, min(hours_observed), max(hours_observed)
FROM r2.heat_st GROUP BY 1 ORDER BY 1;
