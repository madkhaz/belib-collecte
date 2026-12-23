"""
Belib' live-status collector (Paris open data).

Run every ~5 minutes. Each run:
  1. downloads the current status of every Belib' charge point
     (opendata.paris.fr, dataset belib-points-de-recharge-pour-vehicules-electriques-disponibilite-temps-reel);
  2. compares it with the last known state (state/last.json);
  3. appends ONLY the points whose status changed to data/events/YYYY/MM/YYYY-MM-DD.csv;
  4. keeps one full snapshot per day in data/snapshots/YYYY-MM-DD.json.gz.

The first run writes every point once (its starting state). A missed run is just a gap:
the next run records whatever changed in between.
Standard library only, no pip install needed.
"""
import csv, gzip, json, os, sys, time, urllib.request
from datetime import datetime, timezone

DATASET = "belib-points-de-recharge-pour-vehicules-electriques-disponibilite-temps-reel"
URL = f"https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{DATASET}/exports/json"
ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(ROOT, "state", "last.json")
ID_FIELDS = ["id_pdc", "id_pdc_itinerance", "id_pdc_local"]
STATUS_FIELDS = ["statut_pdc", "etat_pdc", "occupation_pdc", "statut"]
TIME_FIELDS = ["last_updated", "horodatage", "date_maj", "derniere_maj"]
EVENT_COLS = ["collected_at_utc", "operator_updated", "id_pdc", "status_raw", "status",
              "adresse_station", "arrondissement", "lat", "lon"]


def fetch(retries=3):
    for i in range(retries):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "belib-collecte (research)",
                                                       "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read()
            if body[:2] == b"\x1f\x8b":  # the server sometimes sends the file gzip-compressed
                body = gzip.decompress(body)
            return json.loads(body.decode("utf-8"))
        except Exception as e:  # network hiccup: wait and retry
            print(f"fetch failed ({e}), retry {i + 1}/{retries}", file=sys.stderr)
            time.sleep(15)
    sys.exit("could not download the Belib feed")


def pick(rec, names):
    for n in names:
        if rec.get(n) not in (None, ""):
            return n
    return None


def normalise(raw):
    s = (raw or "").lower()
    if "occup" in s or "en charge" in s or "réserv" in s or "reserv" in s:
        return "occupied"
    if "disponible" in s or "libre" in s:
        return "available"
    if "maintenance" in s or "hors" in s or "panne" in s or "indisponible" in s:
        return "out_of_service"
    return "unknown"


def coords(rec):
    c = rec.get("coordonneesxy") or rec.get("geo_point_2d") or {}
    if isinstance(c, dict):
        return c.get("lat"), c.get("lon")
    return None, None


def main():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    stamp = now.isoformat()
    records = fetch()
    if not records:
        sys.exit("feed returned no records")

    id_f, st_f, t_f = pick(records[0], ID_FIELDS), pick(records[0], STATUS_FIELDS), pick(records[0], TIME_FIELDS)
    if not id_f or not st_f:
        sys.exit(f"unknown feed format, fields are: {sorted(records[0].keys())}")

    last = {}
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            last = json.load(f)

    rows, current = [], {}
    for r in records:
        pid = str(r.get(id_f))
        raw = str(r.get(st_f) or "")
        current[pid] = raw
        if last.get(pid) == raw:
            continue
        lat, lon = coords(r)
        rows.append({
            "collected_at_utc": stamp,
            "operator_updated": r.get(t_f, "") if t_f else "",
            "id_pdc": pid, "status_raw": raw, "status": normalise(raw),
            "adresse_station": r.get("adresse_station", ""),
            "arrondissement": r.get("arrondissement", ""),
            "lat": lat, "lon": lon,
        })

    day = now.strftime("%Y-%m-%d")
    if rows:
        path = os.path.join(ROOT, "data", "events", now.strftime("%Y"), now.strftime("%m"), f"{day}.csv")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        new = not os.path.exists(path)
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=EVENT_COLS)
            if new:
                w.writeheader()
            w.writerows(rows)

    snap = os.path.join(ROOT, "data", "snapshots", f"{day}.json.gz")
    if not os.path.exists(snap):
        os.makedirs(os.path.dirname(snap), exist_ok=True)
        with gzip.open(snap, "wt", encoding="utf-8") as f:
            json.dump({"collected_at_utc": stamp, "records": records}, f)

    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(current, f)

    with open(os.path.join(ROOT, "state", "runs.log"), "a", encoding="utf-8") as f:
        f.write(f"{stamp}\t{len(records)} points\t{len(rows)} changes\n")
    print(f"{stamp}: {len(records)} points, {len(rows)} changes (id={id_f}, status={st_f}, time={t_f})")


if __name__ == "__main__":
    main()
