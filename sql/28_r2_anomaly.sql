-- Small anomaly module (H6, optional): unusual hourly traffic per airport, live data only (multi-day).
-- Only hours observed with coverage >= 0.8 and quality_ok. Reference = same airport and same local hour of day,
-- needing at least 4 observed days. Two classical rules:
--   robust z (Iglewicz-Hoaglin): 0.6745 (x - median) / MAD, flag |z| > 3.5
--   Tukey fences:                x < Q1 - 1.5 IQR  or  x > Q3 + 1.5 IQR
-- The identical computation is repeated in Python (src/analysis/validate.py).
DROP TABLE IF EXISTS r2.anomaly CASCADE;
CREATE TABLE r2.anomaly AS
WITH x AS (
  SELECT m.ident, m.local_date, m.local_hour, (m.dep + m.arr)::float AS movements
  FROM r2.hourly_movements m JOIN r2.coverage c ON c.source = m.source AND c.hour_utc = m.hour_utc
  WHERE m.source = 'live' AND c.coverage >= 0.8 AND c.quality_ok),
q AS (
  SELECT ident, local_hour, count(*) AS days,
         percentile_cont(0.5)  WITHIN GROUP (ORDER BY movements) AS med,
         percentile_cont(0.25) WITHIN GROUP (ORDER BY movements) AS q1,
         percentile_cont(0.75) WITHIN GROUP (ORDER BY movements) AS q3
  FROM x GROUP BY ident, local_hour HAVING count(*) >= 4),
mad AS (
  SELECT x.ident, x.local_hour, percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(x.movements - q.med)) AS mad
  FROM x JOIN q USING (ident, local_hour) GROUP BY 1, 2)
SELECT x.ident, x.local_date, x.local_hour, x.movements, q.days, q.med, mad.mad, q.q1, q.q3,
       CASE WHEN mad.mad > 0 THEN 0.6745 * (x.movements - q.med) / mad.mad END AS robust_z,
       COALESCE(abs(0.6745 * (x.movements - q.med) / nullif(mad.mad, 0)) > 3.5, false) AS flag_z,
       (x.movements < q.q1 - 1.5 * (q.q3 - q.q1) OR x.movements > q.q3 + 1.5 * (q.q3 - q.q1)) AS flag_iqr
FROM x JOIN q USING (ident, local_hour) JOIN mad USING (ident, local_hour);

SELECT ident, count(*) AS hours, count(*) FILTER (WHERE flag_z) AS flag_z, count(*) FILTER (WHERE flag_iqr) AS flag_iqr,
       count(*) FILTER (WHERE flag_z AND flag_iqr) AS both FROM r2.anomaly GROUP BY 1 ORDER BY 1;
SELECT * FROM r2.anomaly WHERE flag_z OR flag_iqr ORDER BY ident, local_date, local_hour;
