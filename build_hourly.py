"""
Turns the collected change events into an hourly table per Belib' station.

For every charge point it rebuilds a step timeline (a status lasts until the next change),
cuts it into hours, and sums per station. Output columns (one row per station-hour):
  station, hour_start_utc, points_seen, occupied_avg, available_avg, out_of_service_avg,
  unknown_avg, in_service_avg, occupancy_rate, all_occupied_minutes, coverage
  - *_avg: average number of points in that status over the hour (same idea as the
    "Plugs charging (hourly average)" columns of the original Belib dataset)
  - occupancy_rate = occupied_avg / in_service_avg
  - all_occupied_minutes: minutes in the hour with every in-service point occupied
    (saturation = a proxy for unserved demand)
  - coverage: share of the hour covered by successful collector runs (drop low values)

Usage:  python build_hourly.py  [--start 2027-01-01] [--end 2027-03-01]  ->  belib_hourly.csv
Needs pandas.
"""
import argparse, glob, os
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
STATES = ["occupied", "available", "out_of_service", "unknown"]
MAX_GAP = pd.Timedelta(minutes=20)  # runs further apart than this count as a collection gap


def station_of(df):
    # The Paris feed gives each point's station address: points sharing an address form one station.
    # Fall back to the point id without its last "*" part when the address is missing.
    addr = df["adresse_station"].fillna("").astype(str).str.strip()
    alt = df["id_pdc"].astype(str).str.rsplit("*", n=1).str[0]
    return addr.where(addr != "", alt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--out", default="belib_hourly.csv")
    ap.add_argument("--max-gap", type=float, default=20, help="minutes between runs still counted as covered")
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(ROOT, "data", "events", "*", "*", "*.csv")))
    ev = pd.concat([pd.read_csv(f, dtype={"id_pdc": str}) for f in files], ignore_index=True)
    ev["t"] = pd.to_datetime(ev["collected_at_utc"], utc=True)
    ev = ev.sort_values(["id_pdc", "t"]).drop_duplicates(["id_pdc", "t"], keep="last")
    ev["station"] = station_of(ev)

    runs = pd.read_csv(os.path.join(ROOT, "state", "runs.log"), sep="\t", header=None, usecols=[0])[0]
    runs = pd.to_datetime(runs, utc=True).sort_values().reset_index(drop=True)
    t0 = pd.Timestamp(a.start, tz="UTC") if a.start else runs.min().floor("h")
    t1 = pd.Timestamp(a.end, tz="UTC") if a.end else runs.max().floor("h")
    hours = pd.date_range(t0, t1, freq="h", inclusive="left")

    # coverage: time between consecutive runs counts only if the gap is small
    seg = pd.DataFrame({"a": runs[:-1].reset_index(drop=True), "b": runs[1:].reset_index(drop=True)})
    seg = seg[(seg.b - seg.a) <= pd.Timedelta(minutes=a.max_gap)]
    cov = pd.Series(0.0, index=hours)
    for h in hours:
        he = h + pd.Timedelta(hours=1)
        s = (seg.b.clip(upper=he) - seg.a.clip(lower=h)).dt.total_seconds().clip(lower=0).sum()
        cov[h] = min(s / 3600, 1.0)

    # intervals: each status holds until the point's next event (or the last run)
    ev["t_end"] = ev.groupby("id_pdc")["t"].shift(-1).fillna(runs.max())
    iv = ev[["station", "id_pdc", "status", "t", "t_end"]]
    out = []
    for h in hours:
        he = h + pd.Timedelta(hours=1)
        x = iv[(iv.t < he) & (iv.t_end > h)].copy()
        if x.empty:
            continue
        x["sec"] = (x.t_end.clip(upper=he) - x.t.clip(lower=h)).dt.total_seconds()
        g = x.pivot_table(index="station", columns="status", values="sec", aggfunc="sum", fill_value=0)
        for s in STATES:
            if s not in g:
                g[s] = 0.0
        g = g[STATES] / 3600.0
        g.columns = [f"{s}_avg" for s in STATES]
        g["points_seen"] = x.groupby("station")["id_pdc"].nunique()
        g["in_service_avg"] = g["occupied_avg"] + g["available_avg"]

        # minutes with every in-service point occupied (sampled every 5 minutes)
        sat = pd.Series(0, index=g.index)
        for m in pd.date_range(h, he, freq="5min", inclusive="left"):
            live = x[(x.t <= m) & (x.t_end > m)]
            occ = live[live.status == "occupied"].groupby("station").size()
            ins = live[live.status.isin(["occupied", "available"])].groupby("station").size()
            full = ins[(ins > 0) & (occ.reindex(ins.index, fill_value=0) == ins)].index
            sat[sat.index.isin(full)] += 5
        g["all_occupied_minutes"] = sat
        g["hour_start_utc"] = h
        out.append(g.reset_index())

    res = pd.concat(out, ignore_index=True)
    res["occupancy_rate"] = (res.occupied_avg / res.in_service_avg).where(res.in_service_avg > 0)
    res["coverage"] = res.hour_start_utc.map(cov)
    cols = ["station", "hour_start_utc", "points_seen", "occupied_avg", "available_avg",
            "out_of_service_avg", "unknown_avg", "in_service_avg", "occupancy_rate",
            "all_occupied_minutes", "coverage"]
    res[cols].round({c: 4 for c in cols[2:]}).to_csv(a.out, index=False)
    print(f"{a.out}: {len(res)} station-hours, {res.station.nunique()} stations, {len(hours)} hours")


if __name__ == "__main__":
    main()
