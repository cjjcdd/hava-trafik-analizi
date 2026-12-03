-- Read-only checks quoted in Report 2: repeated departures (the double counting fixed in 22_r2_flights.sql,
-- kept here as a regression check, and still present in the Report 1 tables), low-level coverage around LTFM,
-- and the stop criterion of book Sect. 10.2.2.
BEGIN READ ONLY;
\echo == same aircraft, airport and kind again within 5 minutes (expected: at most a handful, no departures)
SELECT source, ident, kind, count(*) FILTER (WHERE gap <= interval '5 min') AS repeated
FROM (SELECT e.source, e.ident, e.kind,
             lead(e.t_event) OVER (PARTITION BY e.source, f.icao24, e.ident, e.kind ORDER BY e.t_event) - e.t_event AS gap
      FROM r2.events e JOIN r2.flights f USING (flightid)) x
GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;

\echo == the same count on the Report 1 pipeline (public.airportevents)
SELECT ident, kind, count(*) AS events, count(*) FILTER (WHERE gap <= interval '5 min') AS repeated
FROM (SELECT ident, kind, lead(t_in) OVER (PARTITION BY icao24, ident, kind ORDER BY t_in) - t_in AS gap
      FROM public.airportevents) x
GROUP BY 1, 2 ORDER BY 1, 2;

\echo == aircraft seen below 1200 m within 15 km of LTFM, per UTC hour (2022)
WITH a AS (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(lon, lat), 4326), 32635) AS g
           FROM public.ref_airports WHERE ident = 'LTFM')
SELECT extract(hour FROM p.etts AT TIME ZONE 'UTC')::int AS h,
       count(DISTINCT p.icao24) FILTER (WHERE p.geoaltitude < 1200) AS low_aircraft,
       count(DISTINCT p.icao24) AS any_aircraft
FROM r2.points p JOIN a ON ST_DWithin(p.geom, a.g, 15000)
WHERE p.source = 'weekly' GROUP BY 1 ORDER BY 1;

\echo == stop criterion of book 10.2.2: speed < 1 m/s
SELECT s.source,
       count(DISTINCT flightid) FILTER (WHERE duration(p) >= interval '60 minutes') AS flights_60min,
       count(DISTINCT flightid) FILTER (WHERE duration(p) >= interval '1 minute') AS flights_1min
FROM (SELECT source, flightid, unnest(spans(whenTrue(speed(trip) #< 1))) AS p FROM r2.flights) s
GROUP BY 1 ORDER BY 1;
COMMIT;
