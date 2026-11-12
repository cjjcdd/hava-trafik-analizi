-- FlightsInput: book 5.1.4 columns + source/EtTs/Geo. Squawk kept as text (octal code, leading zeros matter).
CREATE TABLE IF NOT EXISTS FlightsInput(
  Et bigint, ICAO24 varchar(20), Lat float, Lon float, Velocity float, Heading float,
  VertRate float, CallSign varchar(10), OnGround boolean, Alert boolean, SPI boolean,
  Squawk text, BaroAltitude numeric(7,2), GeoAltitude numeric(7,2),
  LastPosUpdate numeric(13,3), LastContact numeric(13,3),
  source text, EtTs timestamptz, Geo geometry(Point,4326));
