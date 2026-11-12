# Istanbul Air Traffic Analysis

Spatio-temporal analysis of ADS-B state vectors over the Istanbul area with [MobilityDB](https://mobilitydb.com) (PostgreSQL + PostGIS) and Python.

The repository contains:

- a SQL pipeline that cleans OpenSky state vectors and builds one `tgeompoint` trajectory per flight,
- queries Q1–Q6 and a spatial heat map,
- loaders for OpenSky weekly samples and reference data,
- a collector for the OpenSky live API.

## Requirements

- Docker
- Python 3.11 or later (tested with 3.12)
- `psql` client, `make`, `curl`
- An OpenSky API client (OAuth2), only for the live collector

## Installation

Start the database:

```bash
docker run -d --name hava_trafik_db -p 127.0.0.1:5434:5432 \
  -e POSTGRES_PASSWORD=<password> -e POSTGRES_DB=hava_trafik \
  -v hava_trafik_pgdata:/var/lib/postgresql/data \
  mobilitydb/mobilitydb:17-3.5-1.3
```

Install the Python dependencies:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Create the configuration file:

```bash
cp .env.example .env
```

Set `PGPASSWORD` in `.env` to the password used above.

## Usage

### Run the full pipeline

```bash
make all
```

`make all` first runs `reset`, which **drops the project tables** in the `hava_trafik` database. Use it only on an empty or disposable database.

### Run individual steps

| Command | Description |
|---|---|
| `make load` | Download one OpenSky weekly sample day and load the Istanbul box into the database. |
| `make sql` | Clean the data, build trajectories, select the Istanbul subset. |
| `make fetch` | Download the reference data (airports, runways, airlines, district boundaries). |
| `make reference` | Load the reference data into the database. |
| `make events` | Classify take-offs and landings at LTFM and LTFJ. |
| `make pairs` | Compute closest approach for crossing routes. |
| `make figures` | Run the queries and write `results/` and `figures/`. |

Select another sample day with `make load DAY=YYYY-MM-DD`. OpenSky weekly samples are published for Mondays.

### Run the live collector

```bash
.venv/bin/python src/collector/opensky_collector.py
```

The collector queries `/states/all` for the Istanbul bounding box every 30 seconds (1 API credit per request) and appends the result to `data/raw/live/YYYY-MM-DD.csv.gz`. It requires `OPENSKY_CLIENT_ID` and `OPENSKY_CLIENT_SECRET` in `.env`.

- Run one collector per OpenSky account.
- The API provides only one hour of history. Data is lost while the collector is not running.

Check the collector:

```bash
scripts/collector_health.sh
```

## Queries

Q1–Q3 cover the point, trajectory and mobility analysis levels.

| Query | Description |
|---|---|
| Q1 | Raw positions during the two busiest hours. |
| Q2 | Flight trajectories for the full day and for a single hour. |
| Q3 | Take-offs and landings at LTFM and LTFJ, classified from airport zone, altitude and vertical rate. |
| Q4 | Entry and exit sectors of the Istanbul box. |
| Q5 | Flights and aircraft per airline. |
| Q6 | Routes that cross in space, with the closest approach in time (`nearestApproachDistance`). |
| Heat map | Flights per 2, 3 and 5 km cell (`spaceTimeSplit`). |

## Configuration

Variables in `.env`:

| Variable | Description |
|---|---|
| `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE` | Database connection. |
| `OPENSKY_CLIENT_ID`, `OPENSKY_CLIENT_SECRET` | OpenSky API client. Required only for the live collector. |

Do not commit `.env`.

## Output

- `results/*.csv`: aggregate result tables.
- `figures/*.png`: maps and plots.

`make figures` also writes `results/q1_points.csv`, `results/q2_trajectories.csv`, `results/q6_selected_pairs.csv` and `figures/fig_q6_pairs.png`. These files contain aircraft identifiers and are excluded from version control.

## Repository layout

```
sql/              Numbered SQL scripts (setup, raw load, cleaning, trips, Istanbul subset, reference data, events, pairs)
src/collector/    OpenSky live collector
src/ingest/       Weekly-sample loader, reference-data loader
src/viz/          Query runner (analyze.py): writes results/ and figures/
scripts/          Collector health check, reference-data download
results/          Aggregate result tables
figures/          Generated figures
Makefile          Pipeline entry points
```

## Data

- [OpenSky Network](https://opensky-network.org) state vectors are not included. Their use is subject to the OpenSky data license: anonymize aircraft identifiers in publications, do not redistribute the data, and delete it when the research ends. Cite M. Schäfer et al., "Bringing up OpenSky: A large-scale ADS-B sensor network for research", IPSN 2014.
- `scripts/fetch_reference_data.sh` downloads [OurAirports](https://ourairports.com/data/), [OpenFlights](https://openflights.org/data.html) `airlines.dat` and [GADM](https://gadm.org) 4.1 Turkey level-2 boundaries. Each is subject to its own terms. GADM data must not be redistributed.
- The SQL is adapted from the [MobilityDB data-science book companion code](https://github.com/MobilityDB/MobilityDataScienceBook).
