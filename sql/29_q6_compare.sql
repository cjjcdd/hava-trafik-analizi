-- Q6: the book's formulation (Sect. 5.1.6, Query 5.4: atMin of the temporal distance) next to
-- nearestApproachDistance, on the three example pairs (table r2.q6_examples, see sql/35_r2_q6.sql).
-- Only pseudonymous ids are printed.
SELECT e.k, a.anon_id AS a, b.anon_id AS b,
       round(minValue(atMin(a.trip <-> b.trip))::numeric, 2) AS atmin_distance_m,
       round(nearestApproachDistance(a.trip, b.trip)::numeric, 2) AS nearest_approach_distance_m,
       (minValue(atMin(a.trip <-> b.trip)) - nearestApproachDistance(a.trip, b.trip)) AS difference_m,
       round(q.dt_cross_s / 60) AS crossing_time_difference_min,
       round(abs(valueAtTimestamp(a.baroalt, q.t_mind) - valueAtTimestamp(b.baroalt, q.t_mind))::numeric) AS baro_dz_m,
       round(abs(valueAtTimestamp(a.geoalt, q.t_mind) - valueAtTimestamp(b.geoalt, q.t_mind))::numeric) AS geo_dz_m,
       q.t_mind <@ a.reliable AND q.t_mind <@ b.reliable AS sampled_at_minimum
FROM r2.q6_examples e
JOIN r2.q6_pairs q ON q.fa = e.fa AND q.fb = e.fb
JOIN r2.flights a ON a.flightid = e.fa JOIN r2.flights b ON b.flightid = e.fb
ORDER BY e.k;

-- The same three pairs: continuous trajectories versus joining the raw rows of the same snapshot time
-- (the point-based alternative, as in sql/31).
SELECT e.k, round(nearestApproachDistance(a.trip, b.trip)::numeric, 2) AS continuous_m,
       (SELECT round(min(ST_Distance(p.geom, r.geom))::numeric, 2)
        FROM r2.points p JOIN r2.points r ON r.source = p.source AND r.et = p.et
        WHERE p.source = 'weekly' AND p.icao24 = a.icao24 AND r.icao24 = b.icao24
          AND p.reason IS NULL AND NOT p.onground AND p.tpos BETWEEN a.t0 AND a.t1
          AND r.reason IS NULL AND NOT r.onground AND r.tpos BETWEEN b.t0 AND b.t1) AS same_snapshot_join_m
FROM r2.q6_examples e
JOIN r2.flights a ON a.flightid = e.fa JOIN r2.flights b ON b.flightid = e.fb
ORDER BY e.k;
