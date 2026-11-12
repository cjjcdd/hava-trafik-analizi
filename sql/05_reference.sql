-- Airport zones in EPSG:32635 (metres) for LTFM and LTFJ (OurAirports coordinates, loaded by load_reference.py)
DROP TABLE IF EXISTS AirportZone;
CREATE TABLE AirportZone AS
SELECT ident, name, ST_Transform(geom, 32635) AS pt, ST_Buffer(ST_Transform(geom, 32635), 10000) AS zone10k,
       elev_ft * 0.3048 AS elev_m
FROM ref_airports WHERE ident IN ('LTFM','LTFJ');
