# belib-collecte

Records the live status of every Belib' charge point in Paris every ~5 minutes, so that a
history exists. The City of Paris publishes the live status
([opendata.paris.fr](https://opendata.paris.fr/explore/dataset/belib-points-de-recharge-pour-vehicules-electriques-disponibilite-temps-reel/))
but keeps no history.

## What it stores
| Path | What |
|---|---|
| `data/events/YYYY/MM/YYYY-MM-DD.csv` | one row each time a point **changes** status: `collected_at_utc, operator_updated, id_pdc, status_raw, status, adresse_station, arrondissement, lat, lon` |
| `data/snapshots/YYYY-MM-DD.json.gz` | the full feed once per day (raw, all fields) |
| `state/last.json` | last known status of every point (used to detect changes) |
| `state/runs.log` | one line per successful run: time, points, changes (used to measure gaps) |

`status` is normalised to `available`, `occupied`, `out_of_service` or `unknown`; `status_raw` keeps the original text.

## Run it
**GitHub Actions (main):** push this folder to a new GitHub repo, then Settings → Actions → General →
Workflow permissions → *Read and write*. The workflow `.github/workflows/collect.yml` then runs on its
own. Start the first run by hand from the Actions tab (*Run workflow*).

**Windows PC (backup):** double-click `run_collector_windows.bat` (PC on and awake).

GitHub's 5-minute schedule is best-effort: runs are often 10–20 minutes apart and some are skipped.
That is fine for hourly data, and `coverage` in the hourly table shows how complete each hour is.

## Build the hourly dataset
```
pip install pandas
python build_hourly.py --start 2027-01-01 --end 2027-03-01
```
Writes `belib_hourly.csv`, one row per station and hour: average number of points occupied /
available / out of service, `occupancy_rate`, `all_occupied_minutes` (station saturated — a proxy for
unserved demand) and `coverage`.

## Licence and citation
Source data: Ville de Paris, ODbL. Credit "Ville de Paris – opendata.paris.fr" when you publish.
