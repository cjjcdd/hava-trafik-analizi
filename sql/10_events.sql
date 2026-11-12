-- Airport events (departure / arrival) for LTFM and LTFJ.  Level: mobility-based (time + altitude + vertical rate).
-- Adapts book 5.1.5 Q5.2 / openSkyDashboards.sql (take-off & landing panels).
-- A trip is a DEPARTURE at airport z if, inside the 10 km zone, it starts below 800 m AGL, gains >100 m,
-- and has a climb phase atValues(VertRate,[1,50]); an ARRIVAL mirrors this (ends below 800 m AGL, loses >100 m,
-- descent phase atValues(VertRate,[-50,-1])).
-- (100 m: on a 3 deg glide the last 10 km is only ~520 m of descent and receivers lose the aircraft ~330 m AGL.)
DROP TABLE IF EXISTS AirportEvents;
CREATE TABLE AirportEvents AS
WITH inz AS (
  SELECT f.FlightId, f.ICAO24, f.CallSign, z.ident, z.elev_m, f.Flight, f.VertRate, f.GeoAltitude,
         atGeometry(f.Flight, z.zone10k) AS ZFlight
  FROM FlightsIst f JOIN AirportZone z ON eIntersects(f.Flight, z.zone10k)),
sp AS (SELECT *, timeSpan(ZFlight) AS zspan FROM inz WHERE ZFlight IS NOT NULL),
alt AS (SELECT *, atTime(GeoAltitude, zspan) AS zalt, atTime(VertRate, zspan) AS zvr FROM sp)
SELECT FlightId, ICAO24, CallSign, ident,
  CASE WHEN startValue(zalt) - elev_m < 800 AND endValue(zalt) - startValue(zalt) > 100
            AND atValues(zvr, floatspan '[1,50]') IS NOT NULL THEN 'DEP'
       WHEN endValue(zalt) - elev_m < 800 AND startValue(zalt) - endValue(zalt) > 100
            AND atValues(zvr, floatspan '[-50,-1]') IS NOT NULL THEN 'ARR' END AS kind,
  startTimestamp(ZFlight) AS t_in, endTimestamp(ZFlight) AS t_out,
  startValue(zalt) AS alt_in, endValue(zalt) AS alt_out,
  atTime(Flight, zspan) AS ZTrip, Flight
FROM alt;
DELETE FROM AirportEvents WHERE kind IS NULL;
CREATE INDEX airportevents_ix ON AirportEvents(ident, kind);
SELECT ident, kind, count(*) FROM AirportEvents GROUP BY 1,2 ORDER BY 1,2;
