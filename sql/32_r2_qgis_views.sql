-- Read-only layers for the QGIS project (schema qgis): one table per layer, integer key "id", geometry "geom".
-- The time-animation layers follow the approach of the MOVE plugin (Schoemans et al., 2022): a moving point is
-- exploded into straight segments with start_t / end_t, which QGIS' native Temporal Controller understands.
DROP SCHEMA IF EXISTS qgis CASCADE;
CREATE SCHEMA qgis;

CREATE TABLE qgis.study_area AS
SELECT 1 AS id, 'Analiz kutusu' AS ad, box::geometry(Polygon, 32635) AS geom FROM r2.study_area
UNION ALL SELECT 2, 'Kutu + 10 km tampon', buffered FROM r2.study_area;

CREATE TABLE qgis.airports AS
SELECT row_number() OVER (ORDER BY ident)::int AS id, ident, name, round(elev_m::numeric, 1) AS kot_m,
       pt::geometry(Point, 32635) AS geom FROM public.airportzone;
CREATE TABLE qgis.airport_rings AS
SELECT row_number() OVER (ORDER BY ident, r)::int AS id, ident, r AS yaricap_km,
       ST_Buffer(pt, r * 1000, 64)::geometry(Polygon, 32635) AS geom
FROM public.airportzone, (VALUES (10), (30), (40)) v(r);

CREATE TABLE qgis.districts AS
SELECT id, name AS ilce, province AS il, round(area_km2::numeric, 1) AS alan_km2,
       geom::geometry(MultiPolygon, 32635) AS geom FROM r2.districts;

-- one line per flight with the attributes used for querying / filtering
CREATE TABLE qgis.flights AS
SELECT f.flightid AS id, f.source AS kaynak, f.anon_id AS ucus, f.callsign AS cagri_isareti, f.airline AS havayolu,
       (f.t0 AT TIME ZONE 'Europe/Istanbul') AS baslangic, (f.t1 AT TIME ZONE 'Europe/Istanbul') AS bitis,
       round((extract(epoch FROM f.t1 - f.t0) / 60)::numeric, 1) AS sure_dk,
       round((f.length_m / 1000)::numeric, 1) AS uzunluk_km,
       round(maxValue(f.geoalt)::numeric) AS en_yuksek_m, round(minValue(f.geoalt)::numeric) AS en_alcak_m,
       e.olaylar, f.traj::geometry(LineString, 32635) AS geom
FROM r2.flights f
LEFT JOIN (SELECT flightid, string_agg(ident || ' ' || CASE kind WHEN 'DEP' THEN 'kalkış' ELSE 'iniş' END, ', ') AS olaylar
           FROM r2.events GROUP BY flightid) e USING (flightid)
WHERE f.in_box;

-- animated segments: weekly day (10 s samples) and the best covered live day
CREATE TABLE qgis.segments AS
WITH days AS (
  SELECT 'weekly'::text AS source, date '2022-06-27' AS d
  UNION ALL
  SELECT 'live', d FROM (SELECT (hour_utc AT TIME ZONE 'UTC')::date AS d, sum(coverage) AS c FROM r2.coverage
                         WHERE source = 'live' AND quality_ok GROUP BY 1 ORDER BY c DESC LIMIT 1) b),
i AS (
  SELECT f.flightid, f.source, f.anon_id, f.geoalt, s.seq
  FROM r2.flights f JOIN days d ON d.source = f.source AND (f.t0 AT TIME ZONE 'UTC')::date = d.d
  CROSS JOIN LATERAL unnest(segments(f.trip)) s(seq)
  WHERE f.in_box)
SELECT row_number() OVER ()::int AS id, source AS kaynak, flightid, anon_id AS ucus,
       (startTimestamp(seq) AT TIME ZONE 'Europe/Istanbul') AS start_t,
       (endTimestamp(seq) AT TIME ZONE 'Europe/Istanbul') AS end_t,
       round(valueAtTimestamp(geoalt, startTimestamp(seq))::numeric) AS irtifa_m,
       trajectory(seq)::geometry AS geom
FROM i WHERE endTimestamp(seq) - startTimestamp(seq) <= interval '2 minutes';
DELETE FROM qgis.segments WHERE GeometryType(geom) <> 'LINESTRING';
ALTER TABLE qgis.segments ALTER COLUMN geom TYPE geometry(LineString, 32635) USING ST_SetSRID(geom, 32635);

CREATE TABLE qgis.gaps AS
SELECT id, source AS kaynak, anon_aircraft AS ucak, same_callsign AS ayni_cagri_isareti,
       (t0 AT TIME ZONE 'Europe/Istanbul') AS oncesi, (t1 AT TIME ZONE 'Europe/Istanbul') AS sonrasi,
       round(gap_min::numeric, 1) AS bosluk_dk, round(straight_km::numeric, 1) AS dogru_km,
       geom::geometry(LineString, 32635) AS geom
FROM r2.gaps;

CREATE TABLE qgis.removed AS
SELECT r.id, r.source AS kaynak, r.reason AS kural_no, r.rule AS kural,
       (r.etts AT TIME ZONE 'Europe/Istanbul') AS durum_zamani, r.pos_age_s AS konum_yasi_s,
       r.geom::geometry(Point, 32635) AS geom
FROM r2.removed r, r2.study_area a WHERE r.reason BETWEEN 3 AND 7 AND ST_Intersects(r.geom, a.box);

CREATE TABLE qgis.safety_events AS
SELECT e.id, e.source AS kaynak, t.label_tr AS esik, e.thr, e.area AS bolge, e.ida AS ucus_a, e.idb AS ucus_b,
       (e.t_min AT TIME ZONE 'Europe/Istanbul') AS en_yakin_an, round(e.duration_s::numeric) AS sure_s,
       round((e.h_min_m / 1852)::numeric, 2) AS yatay_nm, round(e.dz_m::numeric) AS dusey_m,
       round(e.geoalt_a::numeric) AS irtifa_a_m, round(e.geoalt_b::numeric) AS irtifa_b_m,
       ST_Centroid(e.link)::geometry(Point, 32635) AS geom
FROM r2.safety_events e JOIN r2.safety_threshold t USING (thr);

CREATE TABLE qgis.safety_links AS
SELECT e.id, e.source AS kaynak, e.thr, e.area AS bolge, e.link::geometry(LineString, 32635) AS geom
FROM r2.safety_events e;

CREATE TABLE qgis.noise AS
SELECT id, source AS kaynak, h_m::int AS esik_m, name AS ilce, province AS il, flights AS ucus, dep AS kalkis,
       arr AS inis, day AS gunduz, evening AS aksam, night AS gece, round(minutes::numeric, 1) AS toplam_dk,
       round(median_agl_m::numeric) AS ortanca_en_alcak_m, round(flights_per_hour::numeric, 3) AS ucus_saat,
       round(night_per_hour::numeric, 3) AS gece_ucus_saat, geom
FROM r2.noise_district;

CREATE TABLE qgis.noise_grid AS
SELECT id, source AS kaynak, CASE period WHEN 'day' THEN 'gündüz' WHEN 'evening' THEN 'akşam' ELSE 'gece' END AS donem,
       flights AS ucus, round(seconds::numeric) AS ucak_saniye, geom FROM r2.noise_grid;

CREATE TABLE qgis.heat_spatial AS
SELECT id, source AS kaynak, flights AS ucus, geom FROM r2.heat_spatial;
CREATE TABLE qgis.heat_spacetime AS
SELECT id, source AS kaynak, local_hour AS saat, hours_observed AS gozlem_saati,
       round(mean_flights::numeric, 2) AS ortalama_ucus, t_from, t_to, geom FROM r2.heat_st;

CREATE TABLE qgis.clusters AS
SELECT c.id, c.source AS kaynak, c.ident, CASE c.kind WHEN 'DEP' THEN 'kalkış' ELSE 'iniş' END AS tur,
       COALESCE(c.dbscan, -1) AS dbscan, c.kmeans, c.block_6h * 6 AS saat_dilimi,
       COALESCE(c.dbscan_6h, -1) AS dbscan_6saat, f.anon_id AS ucus, c.geom
FROM r2.clusters c JOIN r2.flights f USING (flightid);

DO $$
DECLARE t text; g text;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'qgis' LOOP
    EXECUTE format('ALTER TABLE qgis.%I ADD PRIMARY KEY (id)', t);
    EXECUTE format('CREATE INDEX ON qgis.%I USING gist(geom)', t);
    EXECUTE format('ANALYZE qgis.%I', t);
  END LOOP;
END $$;
CREATE INDEX ON qgis.segments(start_t);
CREATE INDEX ON qgis.segments(end_t);

SELECT relname, reltuples::bigint FROM pg_class c JOIN pg_namespace n ON n.oid = relnamespace
WHERE nspname = 'qgis' AND relkind = 'r' ORDER BY 1;

-- keep the read-only QGIS role (scripts/setup_qgis_access.sh) working after a rebuild of this schema
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hava_qgis') THEN
    GRANT USAGE ON SCHEMA public, r2, qgis TO hava_qgis;
    GRANT SELECT ON ALL TABLES IN SCHEMA public, r2, qgis TO hava_qgis;
  END IF;
END $$;
