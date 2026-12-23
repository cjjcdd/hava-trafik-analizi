# Full pipeline from an empty hava_trafik DB:  make all
# Requires: docker container hava_trafik_db running (see README), .venv, .env.  WARNING: `reset` drops the project tables.
SHELL := /bin/bash
PY := .venv/bin/python
DAY := 2022-06-27
PSQL = set -a; . ./.env; set +a; psql -v ON_ERROR_STOP=1 -q

all: reset load sql fetch reference events pairs figures

reset:
	@test "$(CONFIRM)" = "YES" || { echo "REFUSED: 'reset' drops FlightsInput. The 2022 weekly sample can no longer be downloaded."; \
	  echo "Back up the database first, then run: make reset CONFIRM=YES"; exit 1; }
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


.PHONY: all reset load sql fetch reference events pairs figures cpa label-cards label label-score

# ---------------------------------------------------------------- Report 2 (schema r2; never touches public.*)
CUTOFF := 2026-12-01
RUNS := 5
R2SQL = $(PSQL) -f sql/$(1).sql
TRAFFIC := env -u PYTHONPATH .venv-traffic/bin/python

r2: r2-data r2-analysis

r2-data:
	$(call R2SQL,20_r2_setup)
	$(PY) src/ingest/load_live.py $(CUTOFF)
	$(call R2SQL,21_r2_clean)
	$(call R2SQL,22_r2_flights)
	$(PY) src/ingest/load_districts_r2.py

r2-analysis:
	$(call R2SQL,23_r2_events)
	$(call R2SQL,24_r2_heat)
	$(call R2SQL,25_r2_safety)
	$(call R2SQL,26_r2_noise)
	$(call R2SQL,27_r2_cluster)
	$(call R2SQL,28_r2_anomaly)
	$(call R2SQL,30_r2_gaps)
	$(call R2SQL,31_r2_publications)
	$(call R2SQL,32_r2_qgis_views)
	$(call R2SQL,36_r2_cpa)
	$(call R2SQL,33_r2_integrity)

# needs the Report 1 tables (public.FlightsIst, public.FlightsClean)
q6-compare:
	$(call R2SQL,35_r2_q6)
	$(call R2SQL,29_q6_compare)
	$(PY) src/viz/r2_q6.py

validate:
	$(PY) src/analysis/validate.py

venv-traffic:
	python3 -m venv .venv-traffic && .venv-traffic/bin/pip install -r requirements-traffic.txt

validate-traffic:
	TRAFFIC_AIRPORTS=all $(TRAFFIC) src/analysis/traffic_validate.py weekly live
	cp results/r2/traffic_validation_weekly_live.csv results/r2/traffic_validation_default_weekly_live.csv
	$(TRAFFIC) src/analysis/traffic_difference.py
	cp results/r2/traffic_difference.csv results/r2/traffic_difference_default.csv
	$(TRAFFIC) src/analysis/traffic_validate.py weekly live
	$(TRAFFIC) src/analysis/traffic_difference.py

r2-figures:
	$(PY) src/viz/r2_data.py
	$(PY) src/viz/r2_analysis.py
	$(PY) src/viz/r2_publications.py

# run on an IDLE machine; regenerates the timing tables, timing figures and the dashboard
timing:
	$(PY) src/analysis/bench_timing.py --runs $(RUNS)
	$(PY) src/viz/r2_timing.py
	$(PY) src/viz/r2_timing_md.py
	$(PY) web/build_dashboard.py

qgis:
	$(call R2SQL,32_r2_qgis_views)
	$(call R2SQL,36_r2_cpa)
	scripts/setup_qgis_access.sh
	env -u PYTHONPATH QT_QPA_PLATFORM=offscreen /usr/bin/python3 qgis/build_project.py

dashboard:
	$(PY) web/build_dashboard.py

animation:
	$(PY) src/viz/r2_animation.py

# preview build of the TikZ diagrams (output and LaTeX by-products stay in diagrams/build, git-ignored)
diagrams:
	diagrams/build.sh

.PHONY: r2 r2-data r2-analysis q6-compare validate venv-traffic validate-traffic r2-figures timing qgis dashboard animation diagrams

# CPA (closest point of approach): tables, figures and the dashboard section; reads r2.safety_* and r2.flights only
cpa:
	$(call R2SQL,36_r2_cpa)
	$(PY) src/viz/r2_cpa_figs.py
	$(PY) web/build_dashboard.py

# Manual check of the take-off / landing rule (card interface on http://127.0.0.1:8765)
label-cards:
	$(PY) src/analysis/label_cards.py
	$(TRAFFIC) src/analysis/label_traffic.py
label:
	$(PY) src/analysis/label_ui.py
label-score:
	$(PY) src/analysis/label_score.py
	$(PY) src/analysis/label_rule_sensitivity.py
