-- Short, fast queries for the progress video (read-only).  Run:  scripts/video_demo.sh [step]
\pset pager off
\if :{?step}
\else
  \set step 0
\endif
SELECT :step IN (0, 1) AS s1, :step IN (0, 2) AS s2, :step IN (0, 3) AS s3, :step IN (0, 4) AS s4,
       :step IN (0, 5) AS s5, :step IN (0, 6) AS s6, :step IN (0, 7) AS s7 \gset

\if :s1
\echo '\n=== 1) Metrik veri hattı: yörüngeler doğrudan EPSG:32635 (metre) ==='
SELECT source, count(*) AS ucus, count(*) FILTER (WHERE in_box) AS kutu_icinde, count(DISTINCT icao24) AS ucak,
       max(SRID(trip)) AS srid FROM r2.flights GROUP BY source ORDER BY source DESC;
SELECT ST_Distance(a.pt, b.pt)::int AS "LTFM-LTFJ (m)" FROM public.airportzone a, public.airportzone b
WHERE a.ident = 'LTFM' AND b.ident = 'LTFJ';
\endif

\if :s2
\echo '\n=== 2) Temizlik: silinen her satır kural numarasıyla saklanıyor ==='
SELECT step AS kural, rule AS aciklama, rows_removed AS silinen, pct_of_raw AS "ham %"
FROM r2.clean_stats WHERE source = 'weekly' ORDER BY step;
\endif

\if :s3
\echo '\n=== 3) 10 dakikayı aşan boşluklar (SeqSetGaps, kitap Böl. 10.2.1) ==='
SELECT source, count(*) AS bosluk, count(*) FILTER (WHERE same_callsign) AS ayni_cagri_isareti
FROM r2.gaps GROUP BY source ORDER BY source DESC;
\endif

\if :s4
\echo '\n=== 4) Q6: atMin(f1 <-> f2) ile nearestApproachDistance aynı sonucu veriyor ==='
SELECT 'çift ' || row_number() OVER (ORDER BY a.FlightId) AS cift,
       round(minValue(atMin(a.Flight <-> b.Flight))::numeric, 2) AS "atMin (m)",
       round(nearestApproachDistance(a.Flight, b.Flight)::numeric, 2) AS "nearestApproachDistance (m)"
FROM (VALUES (380, 392), (1681, 1728), (2035, 2089)) v(fa, fb)
JOIN public.FlightsIst a ON a.FlightId = v.fa JOIN public.FlightsIst b ON b.FlightId = v.fb;
\endif

\if :s5
\echo '\n=== 5) Güvenlik: tDwithin (5 NM) ve düşey ayrımın birlikte sağlandığı süreler ==='
SELECT a.anon_id AS ucus_a, b.anon_id AS ucus_b,
       whenTrue(tDwithin(a.trip, b.trip, 9260)) AS yatay_5nm,
       whenTrue(tDwithin(a.trip, b.trip, 9260)) *
         getTime(atValues(a.baroalt - b.baroalt, span(-245.0::float, 245.0, false, false))) AS yatay_ve_dusey
FROM r2.flights a, r2.flights b WHERE a.flightid = 14220 AND b.flightid = 14226;
SELECT t.label_tr AS esik, count(*) FILTER (WHERE e.area = 'terminal') AS terminal,
       count(*) FILTER (WHERE e.area = 'airspace') AS diger
FROM r2.safety_events e JOIN r2.safety_threshold t USING (thr) WHERE source = 'weekly' GROUP BY 1 ORDER BY 1 DESC;
\endif

\if :s6
\echo '\n=== 6) Gürültü: 1.000 m altında en çok geçilen ilçeler (27.06.2022) ==='
SELECT name AS ilce, province AS il, flights AS ucus, day AS gunduz, evening AS aksam, night AS gece
FROM r2.noise_district WHERE source = 'weekly' AND h_m = 1000 ORDER BY flights DESC LIMIT 6;
\endif

\if :s7
\echo '\n=== 7) Kümeleme: ST_ClusterDBSCAN koridorları ==='
SELECT ident, kind, count(*) AS nokta, count(DISTINCT dbscan) AS kume, count(*) FILTER (WHERE dbscan IS NULL) AS gurultu
FROM r2.clusters WHERE source = 'weekly' GROUP BY 1, 2 ORDER BY 1, 2;
\endif
