-- Istanbul regional subset: flights that intersect the analysis box, as tgeompoint in EPSG:32635 (metres).
-- NB 1.3.0: transform() needs a tgeompoint, so cast first (the book's transform(Flight,srid)::tgeompoint fails here).
-- EPSG:32635 area of use is 24-30E; the box reaches 30.5E, scale distortion there ~0.1% (negligible).
DROP TABLE IF EXISTS IstBox;
CREATE TABLE IstBox AS SELECT ST_MakeEnvelope(27.5, 40.3, 30.5, 41.9, 4326) AS env4326,
  ST_Transform(ST_MakeEnvelope(27.5, 40.3, 30.5, 41.9, 4326), 32635) AS env32635;

DROP TABLE IF EXISTS FlightsIst CASCADE;
CREATE TABLE FlightsIst AS
SELECT f.FlightId, f.ICAO24, f.CallSign,
  transform(f.Flight::tgeompoint, 32635) AS Flight,
  f.Velocity, f.Heading, f.VertRate, f.GeoAltitude, f.T0, f.T1, f.NPts
FROM Flights f, IstBox b
WHERE eIntersects(f.Flight::tgeompoint, b.env4326)
  AND ST_GeometryType(trajectory(f.Flight::tgeompoint)) = 'ST_LineString';
ALTER TABLE FlightsIst ADD PRIMARY KEY (FlightId);
CREATE INDEX flightsist_gist ON FlightsIst USING gist(Flight);
ANALYZE FlightsIst;
