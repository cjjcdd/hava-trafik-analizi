-- Clustering (H2, book Sect. 10.5: PostGIS vs Python). Input: for every departure (arrival) the first (last)
-- position outside a 30 km ring around the airport - i.e. where the departure leaves / the arrival enters the
-- terminal area. Clusters on that ring are the departure and arrival corridors.
-- DBSCAN: eps = 2500 m, minpoints = 5 (PostGIS and scikit-learn both count the point itself).
-- eps is justified by the k-distance plot (src/viz/r2_cluster.py). The same table is clustered in Python.
DROP TABLE IF EXISTS r2.ring_points CASCADE;
CREATE TABLE r2.ring_points AS
WITH s AS (
  SELECT e.source, e.flightid, e.ident, e.kind, e.t_event, z.pt, ST_Buffer(z.pt, 30000, 64) AS ring,
    atTime(f.trip, CASE e.kind WHEN 'DEP' THEN span(e.t_in - interval '1 minute', e.t_in + interval '30 minutes')
                               ELSE span(e.t_out - interval '30 minutes', e.t_out + interval '1 minute') END) AS seg
  FROM r2.events e JOIN r2.flights f USING (flightid) JOIN public.airportzone z ON z.ident = e.ident),
o AS (SELECT *, minusGeometry(seg, ring) AS outside FROM s WHERE seg IS NOT NULL AND eIntersects(seg, ring)),
p AS (
  SELECT source, flightid, ident, kind, t_event, pt,
         CASE kind WHEN 'DEP' THEN startValue(outside) ELSE endValue(outside) END AS geom
  FROM o WHERE outside IS NOT NULL)
SELECT row_number() OVER (ORDER BY source, ident, kind, t_event, flightid)::int AS id, source, flightid, ident, kind,
       t_event, extract(hour FROM t_event AT TIME ZONE 'Europe/Istanbul')::int AS local_hour,
       degrees(ST_Azimuth(pt, geom)) AS bearing_deg,
       geom::geometry(Point, 32635) AS geom
FROM p WHERE abs(ST_Distance(geom, pt) - 30000) < 1500;      -- reject points produced by data gaps
ALTER TABLE r2.ring_points ADD PRIMARY KEY (id);

DROP TABLE IF EXISTS r2.clusters CASCADE;
CREATE TABLE r2.clusters AS
WITH d AS (
  SELECT *,
    ST_ClusterDBSCAN(geom, eps := 2500, minpoints := 5) OVER (PARTITION BY source, ident, kind ORDER BY id) AS dbscan,
    -- spatio-temporal variant: the same algorithm inside 6-hour blocks of local time
    ST_ClusterDBSCAN(geom, eps := 2500, minpoints := 5)
      OVER (PARTITION BY source, ident, kind, local_hour / 6 ORDER BY id) AS dbscan_6h
  FROM r2.ring_points),
k AS (SELECT source, ident, kind, greatest(2, count(DISTINCT dbscan))::int AS k FROM d GROUP BY 1, 2, 3)
SELECT d.id, d.source, d.flightid, d.ident, d.kind, d.t_event, d.local_hour, d.local_hour / 6 AS block_6h,
       d.bearing_deg, d.dbscan, d.dbscan_6h, k.k,
       ST_ClusterKMeans(d.geom, k.k) OVER (PARTITION BY d.source, d.ident, d.kind) AS kmeans,
       d.geom
FROM d JOIN k USING (source, ident, kind);
ALTER TABLE r2.clusters ADD PRIMARY KEY (id);

SELECT source, ident, kind, count(*) AS points, count(DISTINCT dbscan) AS dbscan_clusters,
       count(*) FILTER (WHERE dbscan IS NULL) AS noise, max(k) AS k
FROM r2.clusters GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;
