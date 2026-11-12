-- Cleaning (book 5.1.4 + extra rules). Raw FlightsInput is kept; FlightsClean is the cleaned copy.
-- Every rule is counted in clean_stats (exported to results/cleaning_stats.csv).
DROP TABLE IF EXISTS clean_stats;
CREATE TABLE clean_stats(step int, rule text, rows_before bigint, rows_removed bigint, rows_after bigint);

DROP TABLE IF EXISTS FlightsClean;
CREATE TABLE FlightsClean AS
SELECT Et, lower(ICAO24) AS ICAO24, Lat, Lon, Velocity, Heading, VertRate,
       nullif(btrim(CallSign),'') AS CallSign, OnGround, Alert, SPI, Squawk, BaroAltitude, GeoAltitude,
       LastPosUpdate, LastContact, source,
       to_timestamp(Et) AS EtTs, ST_SetSRID(ST_MakePoint(Lon, Lat), 4326) AS Geo
FROM FlightsInput WHERE Lat IS NOT NULL AND Lon IS NOT NULL;
INSERT INTO clean_stats SELECT 1, 'NULL lat/lon removed', (SELECT count(*) FROM FlightsInput),
  (SELECT count(*) FROM FlightsInput) - count(*), count(*) FROM FlightsClean;

CREATE OR REPLACE PROCEDURE _clean_step(n int, rule text, del text) LANGUAGE plpgsql AS $$
DECLARE b bigint; r bigint;
BEGIN
  SELECT count(*) INTO b FROM FlightsClean;
  EXECUTE del; GET DIAGNOSTICS r = ROW_COUNT;
  INSERT INTO clean_stats VALUES (n, rule, b, r, b - r);
END $$;

-- exact duplicates on (ICAO24, Et)
CALL _clean_step(2, 'duplicates on (ICAO24, Et) removed', $q$
  DELETE FROM FlightsClean a USING (
    SELECT ctid AS c, row_number() OVER (PARTITION BY ICAO24, Et ORDER BY LastPosUpdate DESC NULLS LAST) rn
    FROM FlightsClean) d WHERE a.ctid = d.c AND d.rn > 1 $q$);
-- stale positions (age of position > 60 s relative to state time): unreliable low-rate positions
CALL _clean_step(3, 'stale position (Et - LastPosUpdate > 60 s)', $q$
  DELETE FROM FlightsClean WHERE LastPosUpdate IS NOT NULL AND Et - LastPosUpdate > 60 $q$);
-- subsonic civil ceiling: ground speed > 350 m/s (~680 kt) is implausible
CALL _clean_step(4, 'velocity > 350 m/s', $q$ DELETE FROM FlightsClean WHERE Velocity > 350 $q$);
CALL _clean_step(5, 'GeoAltitude < -300 m or > 15000 m', $q$
  DELETE FROM FlightsClean WHERE GeoAltitude < -300 OR GeoAltitude > 15000 $q$);
-- book: ICAO24s with no positions are dropped (cannot occur after rule 1, logged for completeness)
CALL _clean_step(6, 'ICAO24 without any position', $q$
  DELETE FROM FlightsClean WHERE ICAO24 IN (SELECT ICAO24 FROM FlightsClean GROUP BY ICAO24 HAVING count(Lon)=0) $q$);
DROP PROCEDURE _clean_step(int, text, text);

-- Squawk-NULL deletion (book) is NOT applied; only counted (see docs/DECISIONS.md)
INSERT INTO clean_stats SELECT 7, 'INFO: rows with NULL Squawk (kept)', count(*), 0, count(*) FROM FlightsClean WHERE Squawk IS NULL;
INSERT INTO clean_stats SELECT 8, 'INFO: rows OnGround=true (kept, excluded from airborne trajectories)', count(*), 0, count(*) FROM FlightsClean WHERE OnGround;

CREATE INDEX IF NOT EXISTS flightsclean_icao_time ON FlightsClean(ICAO24, EtTs);
ANALYZE FlightsClean;
SELECT * FROM clean_stats ORDER BY step;
