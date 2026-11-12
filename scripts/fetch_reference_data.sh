#!/usr/bin/env bash
# Downloads the third-party reference data into data/reference/ (not redistributed in this repository).
# Sources: OurAirports (public domain), OpenFlights airlines.dat (ODbL), GADM 4.1 Turkey level 2 (free for academic use, no redistribution).
set -euo pipefail
cd "$(dirname "$0")/.."
D=data/reference; mkdir -p "$D/gadm"
get() { [ -s "$2" ] && { echo "have $2"; return; }; echo "fetch $2"; curl -fL --retry 3 -o "$2.part" "$1" && mv "$2.part" "$2"; }
get https://davidmegginson.github.io/ourairports-data/airports.csv "$D/airports.csv"
get https://davidmegginson.github.io/ourairports-data/runways.csv  "$D/runways.csv"
get https://raw.githubusercontent.com/jpatokal/openflights/master/data/airlines.dat "$D/airlines.dat"
get https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_TUR_2.json "$D/gadm/gadm41_TUR_2.json"
