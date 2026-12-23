# Istanbul Air Traffic Analysis

Spatio-temporal analysis of ADS-B state vectors over the Istanbul area with [MobilityDB](https://mobilitydb.com) (PostgreSQL + PostGIS) and Python.

**Try it without a database:** open the [online demo](https://cjjcdd.github.io/hava-trafik-analizi/demo/) (static page, GitHub Pages) or run the full Gradio app locally with `python3 -m venv .venv-demo && .venv-demo/bin/pip install -r demo/requirements-demo.txt && .venv-demo/bin/python demo/app.py`. It lists all candidate proximity events (CPA), has a CPA calculator, the take-off / landing rule and the validation tables; see `demo/README.md`.

The repository contains:

- a metric (EPSG:32635) SQL pipeline that cleans OpenSky state vectors and builds one `tgeompoint` trajectory per flight (schema `r2`),
- take-off / landing classification, spatial / temporal / spatio-temporal heat maps, proximity (safety) analysis with `eDwithin` / `tDwithin`, low-altitude overflights per district (noise indicator), corridor clustering and a small anomaly module,
- an independent Python implementation for validation, and a comparison with the [`traffic`](https://traffic-viz.github.io) library,
- a QGIS project generator, an interactive HTML dashboard, figures and a traffic animation,
- the first version of the pipeline (queries Q1–Q6, schema `public`),
- loaders for reference data and a collector for the OpenSky live API.

## Requirements

- Docker
- Python 3.12 (3.11+ expected to work)
- `psql` client, `make`, `curl`
- An OpenSky API client (OAuth2), for the live collector
- Optional: QGIS 3.34 (project generator), `ffmpeg` (animation), TeX Live with TikZ and `pdftoppm` (diagrams)

## Installation

Start the database:

```bash
docker run -d --name hava_trafik_db -p 127.0.0.1:5434:5432 \
  -e POSTGRES_PASSWORD=<password> -e POSTGRES_DB=hava_trafik \
  -v hava_trafik_pgdata:/var/lib/postgresql/data \
  mobilitydb/mobilitydb:17-3.5-1.3
```

Install the Python dependencies and create the configuration file:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # set PGPASSWORD (and the OpenSky client for the collector)
```

## Data availability

The OpenSky weekly state-vector samples used for the first version (Monday 2022-06-27) **can no longer be downloaded**: on 2026-12-01 the public bucket listed only a placeholder file. `make load` therefore fails on a new installation, and `make reset` refuses to run without `CONFIRM=YES` so that an already loaded sample is not destroyed.

A new installation works with live data:

```bash
set -a; . ./.env; set +a
psql -v ON_ERROR_STOP=1 -f sql/00_setup.sql -f sql/01_raw.sql   # creates the (empty) raw table
make fetch reference                                            # airports, runways, airlines, districts
.venv/bin/python src/collector/opensky_collector.py             # let it run; the API keeps only 1 h of history
make r2 CUTOFF=YYYY-MM-DD                                       # load rows before CUTOFF and build everything
```

Figures, validation and the QGIS themes compare the `weekly` and the `live` source; with live data only, the parts that refer to the 2022 sample are empty or fail.

## Usage (Report 2 pipeline)

| Command | Description |
|---|---|
| `make r2` | Load live files, clean, build trajectories, run all `r2` analyses. |
| `make r2-figures` | Figures and result tables (`figures/r2/`, `results/r2/`). |
| `make validate` | Python re-implementation compared with the ST-SQL results (also draws the clustering figures). |
| `make venv-traffic validate-traffic` | Comparison with `traffic` (separate environment, pandas < 3). |
| `make timing` | Run-time measurements. Run on an idle machine. |
| `make qgis` | QGIS layers, read-only database role, `qgis/hava_trafik.qgz` and one image per map theme. |
| `make dashboard` | `web/out/hava_trafik_pano.html` (single file, opens in a browser). |
| `make animation` | One day of traffic as MP4. |
| `make diagrams` | TikZ design diagrams. |
| `make q6-compare` | Q6 on the metric pipeline: crossing pairs, three example pairs, `atMin(a <-> b)` versus `nearestApproachDistance`, figure (needs the first-version tables to find the earlier example pairs). |
| `make cpa` | CPA tables (`a.trip |=| b.trip` against `nearestApproachDistance`, `atMin` and PostGIS `ST_DistanceCPA`), CPA figures, dashboard section. |
| `make label-cards`, `make label`, `make label-score` | Manual check of the take-off / landing rule: stratified cards, review interface (keyboard, `http://127.0.0.1:8765`), precision / recall against the manual labels and a threshold sensitivity (`results/r2/manual/`, see `docs/MANUEL_ETIKET.md`). |

`make qgis` creates the database role `hava_qgis` (read-only) and adds one entry to `~/.pg_service.conf` and `~/.pgpass`.

## Pipeline

| Script | Content |
|---|---|
| `sql/20_r2_setup.sql` | Schema, metric study area (analysis box + 10 km), unified raw view. |
| `sql/21_r2_clean.sql` | Eight cleaning rules; rows are flagged, not deleted. |
| `sql/22_r2_flights.sql` | `tgeompointSeqSetGaps` (10 min), split by call sign, sampling-quality periods, hourly coverage. |
| `sql/23_r2_events.sql` | Departures / arrivals at LTFM and LTFJ, entry / exit sectors. |
| `sql/24_r2_heat.sql` | Heat maps with `spaceTimeSplit` (3 km, 1 h). |
| `sql/25_r2_safety.sql` | Proximity events: `expandSpace` + `eDwithin` + `tDwithin`, barometric vertical separation. |
| `sql/26_r2_noise.sql` | Low-altitude passes per district and a 1 km exposure grid. |
| `sql/27_r2_cluster.sql`, `28_r2_anomaly.sql` | `ST_ClusterDBSCAN` / `ST_ClusterKMeans`; hourly outliers. |
| `sql/30_r2_gaps.sql` | Data gaps longer than 10 minutes. |
| `sql/31_r2_publications.sql` | Climb phases (`twAvg`), storage ratio, continuous versus point-based proximity. |
| `sql/32_r2_qgis_views.sql` | Layers for QGIS. |
| `sql/36_r2_cpa.sql` | CPA distance and instant per pair and per event with `|=|`, `nearestApproachInstant`, `shortestLine`; 10 s series for the dashboard; QGIS CPA layers. |
| `sql/33_r2_integrity.sql` | Checks every derived trajectory and geometry against the cleaned points; fails on any violation. |
| `sql/34_r2_checks.sql`, `src/analysis/eurocontrol_compare.py` | Regression check for repeated departures, stop criterion (book 10.2.2) and comparison with official daily movement counts. |
| `src/analysis/step_timing.py` | Run time of each analysis step (median of three; scripts run in a rolled-back transaction). |

## Method notes and limitations

- Distances are planar in EPSG:32635; the scale error over the analysis box is below 0.07 %.
- Crowd-sourced ADS-B has coverage gaps, especially at low altitude near the airports. Counts describe observed traffic.
- Proximity events are **candidates**, not separation infringements: clearances, visual separation and parallel-approach procedures are unknown.
- The noise indicator counts low overflights; it does not model sound levels.
- Call signs are valid only within a stretch of positions without a gap longer than 10 minutes (`r2.airborne`, `ttextSeqSetGaps`). Without this, step interpolation carries the previous flight's call sign across the ground time, so that some departures are counted twice and others not at all. The first version (schema `public`) still has this behaviour and is kept unchanged for comparison.
- On part of 20–21 November 2026 live positions were inconsistent with the reported ground speed; affected hours are excluded from the safety and noise analyses.
- Manual labels (196 cards, one reviewer): the take-off / landing rule has precision 0.99-1.00 and recall 0.85-0.91; the misses are flights observed only partially at low altitude. `traffic` finds all movements but with precision 0.68-0.75. Relaxing the thresholds raises recall in-sample but changes event counts markedly and has not been validated on new labels (`results/r2/manual/rule_sensitivity.csv`, `rule_counts.csv`).
- `|=|` is the operator form of `nearestApproachDistance`; the independent check is PostGIS `ST_DistanceCPA` (difference below 0.0001 m on event windows). A CPA over a pair's whole lifetime can be smaller than the CPA inside the event window.
- The Python validation reproduces the same definitions; it checks the computation, not the classification rules.
- Run times depend on the machine and its load; rows measured under load are marked provisional.
- **MobilityDB 1.3.0:** `transform()` modifies its input value in place. A `SELECT` that calls it on a stored temporal column can silently change the cached data. Rebuild the instants with PostGIS `ST_Transform` instead (see `src/analysis/bench_timing.py`).
- **MobilityDB 1.3.0:** `atMin()` of a left-open period whose minimum lies on the excluded bound is empty.

## First version (schema `public`)

`make sql fetch reference events pairs figures` runs the original queries Q1–Q6 (`sql/02`–`11`, `src/viz/analyze.py`) on a loaded weekly sample.

## Data and licences

- [OpenSky Network](https://opensky-network.org) state vectors are not included. Their use is subject to the OpenSky data license: anonymize aircraft identifiers in publications, do not redistribute the data, and delete it when the research ends. Cite M. Schäfer et al., "Bringing up OpenSky: A large-scale ADS-B sensor network for research", IPSN 2014.
- Official movement counts: [EUROCONTROL airport traffic data set](https://ansperformance.eu/reference/dataset/airport-traffic/) (source: EUROCONTROL; non-commercial use, [terms](https://ansperformance.eu/about/disclaimer/)). The raw CSV is not included; place `airport_traffic_2022.csv` in `data/external/eurocontrol/`.
- `scripts/fetch_reference_data.sh` downloads [OurAirports](https://ourairports.com/data/), [OpenFlights](https://openflights.org/data.html) `airlines.dat` and [GADM](https://gadm.org) 4.1 Turkey level-2 boundaries. Each is subject to its own terms. GADM data must not be redistributed (the dashboard embeds it, so it is not part of this repository).
- Basemap tiles: Esri World Light Gray Canvas.
- The SQL is adapted from the [MobilityDB data-science book companion code](https://github.com/MobilityDB/MobilityDataScienceBook) and uses ideas from the [MobilityDB publications](https://mobilitydb.com/publications.html), among them Broniewski et al. (2022) on aviation trajectories, MOVE (Schoemans et al., 2022) and multi-entry trajectory indexing (Schoemans et al., 2024).
