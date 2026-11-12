# Full pipeline from an empty hava_trafik DB:  make all
# Requires: docker container hava_trafik_db running (see README), .venv, .env.  WARNING: `reset` drops the project tables.
SHELL := /bin/bash
PY := .venv/bin/python
DAY := 2022-06-27
PSQL = set -a; . ./.env; set +a; psql -v ON_ERROR_STOP=1 -q

all: reset load sql fetch reference events pairs figures

reset:
	$(PSQL) -c "DROP TABLE IF EXISTS FlightsInput, FlightsClean, FlightsDay, Flights, FlightsIst, IstBox, AirportZone, AirportEvents, CrossPairs, clean_stats, load_log, ref_airports, ref_runways, ref_airlines, ref_districts CASCADE" -f sql/00_setup.sql -f sql/01_raw.sql

load:
	set -a; . ./.env; set +a; $(PY) src/ingest/load_weekly.py $(DAY)

sql:
	$(PSQL) -f sql/02_clean.sql -f sql/03_temporal.sql -f sql/04_istanbul.sql

fetch:
	scripts/fetch_reference_data.sh

reference:
	set -a; . ./.env; set +a; $(PY) src/ingest/load_reference.py
	$(PSQL) -f sql/05_reference.sql

events:
	$(PSQL) -f sql/10_events.sql

pairs:
	$(PSQL) -f sql/11_q6_pairs.sql

figures:
	set -a; . ./.env; set +a; $(PY) src/viz/analyze.py


.PHONY: all reset load sql fetch reference events pairs figures
