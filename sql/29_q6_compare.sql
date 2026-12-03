-- Q6: the book's formulation (Sect. 5.1.6, Query 5.4: atMin of the temporal distance) next to
-- nearestApproachDistance, on the three flight pairs shown in Report 1 (Report 1 tables, schema public).
WITH pairs(fa, fb) AS (VALUES (380, 392), (2035, 2089), (1681, 1728)),
m AS (
  SELECT p.fa, p.fb, a.CallSign AS csa, b.CallSign AS csb,
         atMin(a.Flight <-> b.Flight) AS d,                       -- book: temporal distance, restricted to its minimum
         nearestApproachDistance(a.Flight, b.Flight) AS nad,      -- Report 1: scalar shortcut
         shortestLine(a.Flight, b.Flight) AS line
  FROM pairs p JOIN public.FlightsIst a ON a.FlightId = p.fa JOIN public.FlightsIst b ON b.FlightId = p.fb)
SELECT fa, fb, csa, csb,
       round(minValue(d)::numeric, 2)                         AS atmin_distance_m,
       round(nad::numeric, 2)                                 AS nearest_approach_distance_m,
       (minValue(d) - nad)                                    AS difference_m,
       startTimestamp(d) AT TIME ZONE 'Europe/Istanbul'       AS time_of_minimum_local,
       round(ST_Length(line)::numeric, 2)                     AS shortest_line_m,
       eDwithin(a.Flight, b.Flight, 9260)                     AS ever_within_5nm
FROM m JOIN public.FlightsIst a ON a.FlightId = m.fa JOIN public.FlightsIst b ON b.FlightId = m.fb
ORDER BY fa;

-- The same three pairs: continuous trajectories versus joining the raw rows of the same snapshot time
-- (the point-based alternative).
SELECT a.CallSign AS csa, b.CallSign AS csb, round(nearestApproachDistance(a.Flight, b.Flight)::numeric, 2) AS continuous_m,
  (SELECT round(min(ST_Distance(ST_Transform(p.Geo, 32635), ST_Transform(r.Geo, 32635)))::numeric, 2)
   FROM public.FlightsClean p JOIN public.FlightsClean r ON r.Et = p.Et
   WHERE p.ICAO24 = a.ICAO24 AND r.ICAO24 = b.ICAO24 AND p.EtTs BETWEEN a.T0 AND a.T1 AND r.EtTs BETWEEN b.T0 AND b.T1)
   AS same_snapshot_join_m
FROM (VALUES (380, 392), (1681, 1728), (2035, 2089)) v(fa, fb)
JOIN public.FlightsIst a ON a.FlightId = v.fa JOIN public.FlightsIst b ON b.FlightId = v.fb;
