-- Report 2 pipeline, step 2: cleaning. Nothing is deleted: every raw row is kept in r2.points and gets the
-- number of the FIRST rule it violates (reason IS NULL means the row is used). This keeps the removed rows
-- available for inspection on a map ("what did we clean?").
--   1 no coordinates          2 duplicate (source, icao24, state time)
--   3 stale position (state time - position time > 60 s)   4 ground speed > 350 m/s
--   5 geometric altitude outside [-300, 15000] m
--   6 repeated position: the same position report (equal position time) appearing in a later state vector
--   7 position jump: isolated spike, > 400 m/s AND > 1 km to BOTH the previous and the next position
--   8 outside the study area + 10 km buffer (metric test in EPSG:32635)
DROP TABLE IF EXISTS r2.points CASCADE;
CREATE TABLE r2.points AS
WITH s0 AS (
  SELECT r.*,
         CASE WHEN lat IS NOT NULL AND lon IS NOT NULL
              THEN ST_Transform(ST_SetSRID(ST_MakePoint(lon, lat), 4326), 32635) END AS geom
  FROM r2.raw r),
s1 AS (SELECT s0.*, CASE WHEN geom IS NULL THEN 1 END AS r1 FROM s0),
s2 AS (
  SELECT s1.*, COALESCE(r1, CASE WHEN row_number() OVER (
           PARTITION BY source, icao24, et, (r1 IS NULL) ORDER BY lastposupdate DESC NULLS LAST) > 1 THEN 2 END) AS r2_
  FROM s1),
s3 AS (
  SELECT s2.*, COALESCE(r2_,
           CASE WHEN et - lastposupdate > 60 THEN 3
                WHEN velocity > 350 THEN 4
                WHEN geoaltitude < -300 OR geoaltitude > 15000 THEN 5 END) AS r3
  FROM s2),
s4 AS (
  SELECT s3.*, COALESCE(r3, CASE WHEN row_number() OVER (
           PARTITION BY source, icao24, COALESCE(lastposupdate, et), (r3 IS NULL) ORDER BY et) > 1 THEN 6 END) AS r4
  FROM s3),
s5 AS (
  SELECT s4.*,
         ST_Distance(geom, lag(geom)  OVER w) AS d_prev, extract(epoch FROM to_timestamp(COALESCE(lastposupdate, et)) - to_timestamp(lag(COALESCE(lastposupdate, et))  OVER w)) AS dt_prev,
         ST_Distance(geom, lead(geom) OVER w) AS d_next, extract(epoch FROM to_timestamp(lead(COALESCE(lastposupdate, et)) OVER w) - to_timestamp(COALESCE(lastposupdate, et))) AS dt_next
  FROM s4
  WINDOW w AS (PARTITION BY source, icao24, (r4 IS NULL) ORDER BY COALESCE(lastposupdate, et))),
s6 AS (
  SELECT s5.*, COALESCE(r4, CASE WHEN d_prev > 1000 AND d_next > 1000
                                  AND d_prev > 400 * dt_prev AND d_next > 400 * dt_next THEN 7 END) AS r5
  FROM s5)
SELECT source, et, icao24, lat, lon, velocity, heading, vertrate, callsign, onground, squawk,
       baroaltitude, geoaltitude, lastposupdate, lastcontact,
       to_timestamp(et) AS etts,
       to_timestamp(COALESCE(lastposupdate, et)) AS tpos,          -- time the position was actually measured
       et - lastposupdate AS pos_age_s,
       geom::geometry(Point, 32635) AS geom,
       COALESCE(r5, CASE WHEN NOT ST_DWithin(geom, a.box, a.buffer_m) THEN 8 END)::smallint AS reason
FROM s6 CROSS JOIN r2.study_area a;
CREATE INDEX points_flight_ix ON r2.points(source, icao24, tpos) WHERE reason IS NULL;
CREATE INDEX points_geom_ix ON r2.points USING gist(geom);
ANALYZE r2.points;

DROP TABLE IF EXISTS r2.clean_rule CASCADE;
CREATE TABLE r2.clean_rule(reason smallint PRIMARY KEY, rule_tr text, rule_en text);
INSERT INTO r2.clean_rule VALUES
 (1, 'Boş enlem veya boylam',                       'no coordinates'),
 (2, 'Yinelenen (ICAO24, durum zamanı)',            'duplicate (icao24, state time)'),
 (3, 'Eski konum (durum - konum zamanı > 60 s)',    'stale position > 60 s'),
 (4, 'Yer hızı > 350 m/s',                          'ground speed > 350 m/s'),
 (5, 'Jeodezik irtifa [-300, 15000] m dışında',     'geometric altitude out of range'),
 (6, 'Yinelenen konum bildirimi (aynı konum zamanı)','repeated position report'),
 (7, 'Konum sıçraması (iki komşuya > 400 m/s, > 1 km)', 'isolated position jump'),
 (8, 'Çalışma alanı + 10 km tampon dışında',        'outside study area + 10 km');

CREATE OR REPLACE VIEW r2.clean_stats AS
WITH n AS (SELECT source, count(*) AS raw_rows FROM r2.points GROUP BY source),
r AS (
  SELECT n.source, c.reason, c.rule_tr, n.raw_rows,
         (SELECT count(*) FROM r2.points p WHERE p.source = n.source AND p.reason = c.reason) AS removed
  FROM n CROSS JOIN r2.clean_rule c)
SELECT source, reason AS step, rule_tr AS rule,
       raw_rows - COALESCE(sum(removed) OVER (PARTITION BY source ORDER BY reason
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS rows_before,
       removed AS rows_removed,
       raw_rows - sum(removed) OVER (PARTITION BY source ORDER BY reason) AS rows_after,
       round(100.0 * removed / raw_rows, 2) AS pct_of_raw
FROM r ORDER BY source, step;

SELECT * FROM r2.clean_stats;
