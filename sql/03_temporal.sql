-- Raw -> temporal types (book 5.1.4), airborne rows only, split into sequences at gaps > 10 min
-- (gap threshold from the inter-sample distribution: 10 s sampling, bimodal gaps; docs/DECISIONS.md).
DROP TABLE IF EXISTS FlightsDay CASCADE;
CREATE TABLE FlightsDay(ICAO24, Flight, Velocity, Heading, VertRate, CallSign, GeoAltitude) AS
SELECT ICAO24,
  tgeogpointSeqSetGaps(array_agg(tgeogpoint(Geo::geography, EtTs) ORDER BY EtTs), interval '10 minutes'),
  tfloatSeqSetGaps(array_agg(tfloat(Velocity, EtTs) ORDER BY EtTs) FILTER (WHERE Velocity IS NOT NULL), interval '10 minutes'),
  tfloatSeqSetGaps(array_agg(tfloat(Heading, EtTs) ORDER BY EtTs) FILTER (WHERE Heading IS NOT NULL), interval '10 minutes'),
  tfloatSeqSetGaps(array_agg(tfloat(VertRate, EtTs) ORDER BY EtTs) FILTER (WHERE VertRate IS NOT NULL), interval '10 minutes'),
  ttextSeq(array_agg(ttext(CallSign, EtTs) ORDER BY EtTs) FILTER (WHERE CallSign IS NOT NULL)),
  tfloatSeqSetGaps(array_agg(tfloat(GeoAltitude, EtTs) ORDER BY EtTs) FILTER (WHERE GeoAltitude IS NOT NULL), interval '10 minutes')
FROM (SELECT DISTINCT ON (ICAO24, EtTs) * FROM FlightsClean WHERE NOT OnGround ORDER BY ICAO24, EtTs) f
GROUP BY ICAO24;

-- Split by callsign periods (book), then one row per continuous sequence (FlightId).
DROP TABLE IF EXISTS Flights CASCADE;
CREATE TABLE Flights AS
WITH cs AS (
  SELECT ICAO24, (Rec).Value AS CallSign, (Rec).Time AS FlightPeriod,
    atTime(Flight, (Rec).Time) AS Flight, atTime(Velocity, (Rec).Time) AS Velocity,
    atTime(Heading, (Rec).Time) AS Heading, atTime(VertRate, (Rec).Time) AS VertRate,
    atTime(GeoAltitude, (Rec).Time) AS GeoAltitude
  FROM (SELECT f.*, unnest(f.CallSign) AS Rec FROM FlightsDay f) f),
sq AS (
  SELECT ICAO24, CallSign, unnest(sequences(Flight)) AS Flight, Velocity, Heading, VertRate, GeoAltitude
  FROM cs WHERE Flight IS NOT NULL)
SELECT row_number() OVER (ORDER BY startTimestamp(Flight), ICAO24) AS FlightId,
  ICAO24, CallSign, Flight,
  atTime(Velocity, timeSpan(Flight)) AS Velocity, atTime(Heading, timeSpan(Flight)) AS Heading,
  atTime(VertRate, timeSpan(Flight)) AS VertRate, atTime(GeoAltitude, timeSpan(Flight)) AS GeoAltitude,
  startTimestamp(Flight) AS T0, endTimestamp(Flight) AS T1, numInstants(Flight) AS NPts
FROM sq;
ALTER TABLE Flights ADD PRIMARY KEY (FlightId);
CREATE INDEX flights_gist ON Flights USING gist(Flight);
ANALYZE Flights;
