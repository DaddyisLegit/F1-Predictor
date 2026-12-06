"""Data layer: FastF1 -> tidy CSV tables (one row per driver per race).

Everything downstream reads the CSVs only, so the rest of the project also runs
offline (`--offline`) and on generated demo data (`--demo`).
"""
import time

import numpy as np
import pandas as pd

import config as C

COLUMNS = [
    "year", "round", "event_name", "location", "event_date",
    "abbr", "driver_name", "team", "team_color",
    "grid", "qpos", "quali_time",           # qualifying
    "finish", "points", "sprint_points", "dnf", "status",
]


# ----------------------------------------------------------------------------
# FastF1 helpers
# ----------------------------------------------------------------------------
def _fastf1():
    import fastf1  # lazy import - offline can work
    return fastf1


def configure_cache(): # points towards the data/fastf1_cache so sessions aren't downloaded twice
    ff1 = _fastf1()
    C.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        ff1.logger.LoggingManager.set_level("ERROR")
    except Exception:
        pass
    cache = ff1.Cache
    if hasattr(cache, "configure"):
        try:
            cache.configure(cache_dir=str(C.CACHE_DIR))
            return
        except TypeError:
            pass
    cache.enable_cache(str(C.CACHE_DIR))


def _load(year, rnd, kind, laps=False, tries=2): # loads the sessions and tries 2 times
    ff1 = _fastf1()
    for _ in range(tries):
        try:
            s = ff1.get_session(year, rnd, kind)
            s.load(laps=laps, telemetry=False, weather=False, messages=False)
            return s
        except Exception:
            time.sleep(1.5)
    return None


def _results(session):
    if session is None:
        return None
    try:
        res = session.results
    except Exception:
        return None
    return res if res is not None and len(res) else None


def _td_seconds(s):
    return pd.to_timedelta(s, errors="coerce").dt.total_seconds()


# ----------------------------------------------------------------------------
# Pure converters (unit-testable without network)
# ----------------------------------------------------------------------------
def results_to_rows(race, quali, sprint, meta):
    """FastF1 session.results frames -> list of row dicts in our schema."""
    qmap = {}
    if quali is not None and len(quali):
        cols = [c for c in ("Q1", "Q2", "Q3") if c in quali.columns]
        best = pd.concat([_td_seconds(quali[c]) for c in cols], axis=1).min(axis=1) if cols else None
        for i, (_, r) in enumerate(quali.iterrows()):
            t = best.iloc[i] if best is not None else np.nan
            qmap[r["Abbreviation"]] = (r.get("Position", np.nan), t)
    spmap = {}
    if sprint is not None and len(sprint):
        spmap = dict(zip(sprint["Abbreviation"], pd.to_numeric(sprint["Points"], errors="coerce").fillna(0)))

    rows = []
    for _, r in race.iterrows():
        status = str(r.get("Status", ""))
        finished = status == "Finished" or status.startswith("+") or "Lap" in status
        qpos, qtime = qmap.get(r["Abbreviation"], (np.nan, np.nan))
        rows.append({
            **meta,
            "abbr": r["Abbreviation"],
            "driver_name": r.get("FullName") or r.get("BroadcastName") or r["Abbreviation"],
            "team": r.get("TeamName", ""),
            "team_color": str(r.get("TeamColor", "") or ""),
            "grid": r.get("GridPosition", np.nan),
            "qpos": qpos,
            "quali_time": qtime,
            "finish": r.get("Position", np.nan),
            "points": r.get("Points", 0),
            "sprint_points": spmap.get(r["Abbreviation"], 0.0),
            "dnf": 0 if finished else 1,
            "status": status,
        })
    return rows


def pace_from_laps(laps, min_laps=10):
    """Median clean-air-ish race pace per driver as % off the front-runners.

    Keeps accurate, green-flag laps that are not in/out laps, then takes each
    driver's median lap and compares it to the median of the three quickest drivers.
    (Tyre age and fuel load are not corrected for - it is a rough car-pace signal.)
    """
    if laps is None or len(laps) == 0:
        return pd.DataFrame(columns=["abbr", "pace_gap_pct"])
    l = laps.copy()
    ok = l["LapTime"].notna() & l["PitInTime"].isna() & l["PitOutTime"].isna()
    ok &= l["TrackStatus"].astype(str).eq("1")
    ok &= l["LapNumber"] > 1
    if "IsAccurate" in l.columns:
        ok &= l["IsAccurate"].fillna(False).astype(bool)
    l = l[ok].copy()
    l["t"] = _td_seconds(l["LapTime"])
    g = l.groupby("Driver")["t"]
    med = g.median()[g.count() >= min_laps]
    if len(med) < 4:
        return pd.DataFrame(columns=["abbr", "pace_gap_pct"])
    ref = med.nsmallest(3).median()
    gap = ((med / ref - 1) * 100).clip(upper=15)
    return pd.DataFrame({"abbr": gap.index, "pace_gap_pct": gap.values})


# ----------------------------------------------------------------------------
# Updating the cache from FastF1
# ----------------------------------------------------------------------------
def _read_csv(path, **kw):
    return pd.read_csv(path, **kw) if path.exists() else None


def update_history(start_year, refresh=False, verbose=True):
    """Download any completed race we do not have yet. Safe to Ctrl-C and re-run."""
    ff1 = _fastf1()
    configure_cache()
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)

    hist = None if refresh else _read_csv(C.RESULTS_CSV)
    if hist is None:
        hist = pd.DataFrame(columns=COLUMNS)
    have = set(zip(hist["year"].astype(int), hist["round"].astype(int)))
    sk = _read_csv(C.SKIPPED_CSV)
    skipped = set(zip(sk["year"], sk["round"])) if sk is not None else set()

    today = pd.Timestamp.now().normalize()
    new_rows, new_skipped = [], []

    def flush():
        nonlocal hist, new_rows
        if new_rows:
            hist = pd.concat([hist, pd.DataFrame(new_rows)], ignore_index=True)
            hist.to_csv(C.RESULTS_CSV, index=False)
            new_rows = []

    try:
        for year in range(start_year, today.year + 1):
            try:
                sched = ff1.get_event_schedule(year, include_testing=False)
            except Exception as e:
                print(f"  could not load {year} schedule: {e}")
                continue
            for _, ev in sched.iterrows():
                rnd = int(ev["RoundNumber"])
                date = pd.Timestamp(ev["EventDate"]).normalize()
                if date >= today or (year, rnd) in have or (year, rnd) in skipped:
                    continue
                if verbose:
                    print(f"  loading {year} R{rnd:>2} {ev['EventName']}")
                race = _results(_load(year, rnd, "R"))
                if race is None:
                    if (today - date).days > 10:      # probably cancelled / no data: stop retrying
                        new_skipped.append({"year": year, "round": rnd})
                    continue
                quali = _results(_load(year, rnd, "Q"))
                sprint = None
                if "sprint" in str(ev.get("EventFormat", "")).lower():
                    sprint = _results(_load(year, rnd, "S"))
                meta = {"year": year, "round": rnd, "event_name": ev["EventName"],
                        "location": ev["Location"], "event_date": date.date().isoformat()}
                new_rows += results_to_rows(race, quali, sprint, meta)
            flush()
    finally:
        flush()
        if new_skipped:
            pd.concat([sk if sk is not None else pd.DataFrame(columns=["year", "round"]),
                       pd.DataFrame(new_skipped)]).drop_duplicates().to_csv(C.SKIPPED_CSV, index=False)
    return hist


def update_pace(hist, verbose=True):
    """Add race-pace rows (slow the first time: loads lap data for every race)."""
    configure_cache()
    pace = _read_csv(C.PACE_CSV)
    if pace is None:
        pace = pd.DataFrame(columns=["year", "round", "abbr", "pace_gap_pct"])
    have = set(zip(pace["year"].astype(int), pace["round"].astype(int)))
    races = sorted(set(zip(hist["year"].astype(int), hist["round"].astype(int))) - have)
    new = []
    for i, (year, rnd) in enumerate(races):
        if verbose:
            print(f"  lap pace {year} R{rnd}  ({i + 1}/{len(races)})")
        s = _load(year, rnd, "R", laps=True)
        try:
            p = pace_from_laps(s.laps) if s is not None else None
        except Exception:
            p = None
        if p is None or p.empty:
            p = pd.DataFrame({"abbr": ["_none"], "pace_gap_pct": [np.nan]})  # remember the attempt
        p["year"], p["round"] = year, rnd
        new.append(p)
        if (i + 1) % 5 == 0 or i == len(races) - 1:
            pace = pd.concat([pace] + new, ignore_index=True)
            pace.to_csv(C.PACE_CSV, index=False)
            new = []
    return pace


def fetch_upcoming(hist, verbose=True):
    """Lineup (+ qualifying if it has happened) for the next race on the calendar."""
    ff1 = _fastf1()
    configure_cache()
    today = pd.Timestamp.now().normalize()
    ev = None
    for year in (today.year, today.year + 1):
        try:
            sched = ff1.get_event_schedule(year, include_testing=False)
        except Exception:
            continue
        nxt = sched[pd.to_datetime(sched["EventDate"]).dt.normalize() >= today]
        if len(nxt):
            ev = nxt.iloc[0]
            break
    if ev is None:
        return None
    year, rnd = int(pd.Timestamp(ev["EventDate"]).year), int(ev["RoundNumber"])
    meta = {"year": year, "round": rnd, "event_name": ev["EventName"], "location": ev["Location"],
            "event_date": pd.Timestamp(ev["EventDate"]).date().isoformat()}

    quali = _results(_load(year, rnd, "Q", tries=1))
    if quali is not None and quali["Position"].notna().sum() >= 10:
        rows = results_to_rows(quali.assign(Status="Finished", Points=0, GridPosition=quali["Position"]),
                               quali, None, meta)
        for r in rows:
            r["finish"], r["dnf"] = np.nan, np.nan
        if verbose:
            print(f"  next race: {meta['event_name']} - qualifying done")
    else:
        last = hist[(hist["year"] == hist["year"].max())]
        last = last[last["round"] == last["round"].max()]
        rows = []
        for _, r in last.iterrows():
            rows.append({**meta, "abbr": r["abbr"], "driver_name": r["driver_name"], "team": r["team"],
                         "team_color": r["team_color"], "grid": np.nan, "qpos": np.nan, "quali_time": np.nan,
                         "finish": np.nan, "points": np.nan, "sprint_points": np.nan,
                         "dnf": np.nan, "status": ""})
        if verbose:
            print(f"  next race: {meta['event_name']} - qualifying not done yet (using last race lineup)")
    up = pd.DataFrame(rows, columns=COLUMNS)
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)
    up.to_csv(C.UPCOMING_CSV, index=False)
    return up


# ----------------------------------------------------------------------------
# Loading cached tables
# ----------------------------------------------------------------------------
def load_history():
    hist = _read_csv(C.RESULTS_CSV)
    if hist is None or hist.empty:
        return None
    pace = _read_csv(C.PACE_CSV)
    if pace is not None and len(pace):
        hist = hist.merge(pace[pace["abbr"] != "_none"], on=["year", "round", "abbr"], how="left")
    else:
        hist["pace_gap_pct"] = np.nan
    return hist


def load_upcoming():
    up = _read_csv(C.UPCOMING_CSV)
    if up is None or up.empty:
        return None
    up["pace_gap_pct"] = np.nan
    return up