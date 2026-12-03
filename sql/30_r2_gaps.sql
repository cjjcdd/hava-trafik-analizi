-- "What did we clean?" (advisor): the data gaps longer than 10 minutes at which tgeompointSeqSetGaps splits a
-- trajectory, with the straight segment that linear interpolation WOULD have drawn without the split.
-- same_callsign marks the gaps that only the gap rule splits (the call-sign split alone would not).
DROP TABLE IF EXISTS r2.gaps CASCADE;
CREATE TABLE r2.gaps AS
WITH k AS (
  SELECT source, icao24, tpos AS t1, geom AS g1, callsign AS c1,
         lag(tpos) OVER w AS t0, lag(geom) OVER w AS g0, lag(callsign) OVER w AS c0
  FROM r2.airborne            -- call sign as used for the split (22_r2_flights.sql)
  WINDOW w AS (PARTITION BY source, icao24 ORDER BY tpos))
SELECT row_number() OVER (ORDER BY source, t0, icao24)::int AS id, source,
       'A' || lpad(dense_rank() OVER (ORDER BY source, icao24)::text, 5, '0') AS anon_aircraft, icao24,
       c0 AS callsign_before, c1 AS callsign_after,
       COALESCE(c0 = c1, false) AS same_callsign,
       t0, t1, extract(epoch FROM t1 - t0) / 60.0 AS gap_min,
       ST_Distance(g0, g1) / 1000.0 AS straight_km,
       ST_Distance(g0, g1) / extract(epoch FROM t1 - t0) AS implied_speed_ms,
       ST_Intersects(ST_MakeLine(g0, g1), a.box) AS crosses_box,
       g0::geometry(Point, 32635) AS p_before, g1::geometry(Point, 32635) AS p_after,
       ST_MakeLine(g0, g1)::geometry(LineString, 32635) AS geom
FROM k CROSS JOIN r2.study_area a WHERE t1 - t0 > interval '10 minutes';
ALTER TABLE r2.gaps ADD PRIMARY KEY (id);

-- removed raw rows with their rule (rule 8 = outside the study area is listed separately in maps)
CREATE OR REPLACE VIEW r2.removed AS
SELECT row_number() OVER ()::int AS id, p.source, p.reason, c.rule_tr AS rule, p.etts, p.tpos, p.pos_age_s,
       p.velocity, p.geoaltitude, p.geom
FROM r2.points p JOIN r2.clean_rule c USING (reason) WHERE p.geom IS NOT NULL;

SELECT source, count(*) AS gaps_gt10min, count(*) FILTER (WHERE same_callsign) AS same_callsign,
       count(*) FILTER (WHERE same_callsign AND crosses_box) AS same_cs_crossing_box,
       count(*) FILTER (WHERE gap_min > 30) AS gt30min,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY gap_min)::numeric) AS median_min,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY straight_km) FILTER (WHERE same_callsign)::numeric) AS med_km_same_cs,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY gap_min) FILTER (WHERE same_callsign)::numeric) AS med_min_same_cs
FROM r2.gaps GROUP BY source ORDER BY source;
