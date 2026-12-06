"""Generate DEMO data in the same schema as the FastF1 tables.

Invented teams/drivers so nothing can be mistaken for real results. Used by
`python run.py --demo` and for testing the whole pipeline without network access.
"""
import numpy as np
import pandas as pd

import config as C
from data import COLUMNS

TEAMS = [
    ("Apex Racing", "1F6FEB"), ("Boreal GP", "D6336C"), ("Cobalt Motorsport", "2B8A3E"),
    ("Delta Works", "F08C00"), ("Ember Team", "C92A2A"), ("Fjord Racing", "0C8599"),
    ("Granite GP", "5F3DC4"), ("Helix Motorsport", "868E96"), ("Ion Racing", "A61E4D"),
    ("Jade Team", "2F9E44"),
]
POINTS = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
SPRINT = [8, 7, 6, 5, 4, 3, 2, 1]
SURNAMES = ["Alder", "Bishop", "Castell", "Dorsey", "Ekdahl", "Faro", "Gray", "Holt", "Ibarra", "Jansen",
            "Kern", "Lund", "Mora", "Nagel", "Oduya", "Pryce", "Quist", "Rowe", "Sato", "Thorne",
            "Ueda", "Vance", "Weir", "Xu", "Yates", "Zeller", "Arden", "Brandt", "Crane", "Dunn"]


def generate(first_year=2018, last_year=None, rounds_done_last_year=18, quali_done=False, seed=7, n_rounds=22):
    rng = np.random.default_rng(seed)
    today = pd.Timestamp.now().normalize()
    last_year = last_year or today.year
    n_t = len(TEAMS)
    drivers = [(f"D{i:02d}", f"{SURNAMES[i % len(SURNAMES)]}") for i in range(2 * n_t + 6)]
    skill = {d[0]: rng.normal(0, 0.35) for d in drivers}
    team_aff = rng.normal(0, 0.25, size=(n_t, 12))        # per-track team suitability
    strength = rng.normal(0, 1.0, size=n_t)

    lineup = {t: [drivers[2 * t][0], drivers[2 * t + 1][0]] for t in range(n_t)}
    spare = [d[0] for d in drivers[2 * n_t:]]
    rows, upcoming = [], []
    for year in range(first_year, last_year + 1):
        if year in C.REG_CHANGE_YEARS:
            strength = rng.normal(0, 1.0, size=n_t)
        else:
            strength = 0.75 * strength + rng.normal(0, 0.45, size=n_t)
        for t in range(n_t):                               # a few driver transfers each winter
            if rng.random() < 0.3 and spare:
                j = rng.integers(0, 2)
                out = lineup[t][j]
                lineup[t][j] = spare.pop(0)
                spare.append(out)
        total = n_rounds if year < last_year else rounds_done_last_year + 1
        for rnd in range(1, total + 1):
            is_up = year == last_year and rnd == total
            trk = (rnd - 1) % 12
            date = pd.Timestamp(year, 3, 1) + pd.Timedelta(days=14 * (rnd - 1))
            if year == last_year:
                date = today - pd.Timedelta(days=14 * (total - rnd)) + pd.Timedelta(days=2)
            # slow in-season development drift
            strength = strength + rng.normal(0, 0.025, size=n_t)
            entries = []
            for t, (tname, color) in enumerate(TEAMS):
                for d in lineup[t]:
                    base = strength[t] + team_aff[t, trk] + skill[d]
                    q_perf = base + rng.normal(0, 0.45)
                    r_perf = 0.7 * q_perf + 0.3 * base + rng.normal(0, 0.9)
                    entries.append((d, t, tname, color, q_perf, r_perf))
            order_q = sorted(range(len(entries)), key=lambda i: -entries[i][4])
            qpos = {i: p + 1 for p, i in enumerate(order_q)}
            best_q = max(e[4] for e in entries)
            dnf = rng.random(len(entries)) < 0.08
            race_score = [entries[i][5] - (100 if dnf[i] else 0) - 0.02 * qpos[i] for i in range(len(entries))]
            order_r = sorted(range(len(entries)), key=lambda i: -race_score[i])
            fpos = {i: p + 1 for p, i in enumerate(order_r)}
            sprint_ord = sorted(range(len(entries)), key=lambda i: -(entries[i][5] + rng.normal(0, 0.7)))
            sprint_pts = {i: (SPRINT[p] if p < 8 else 0) for p, i in enumerate(sprint_ord)} if rnd % 5 == 0 else {}
            ev_name, loc = f"Track {trk + 1} Grand Prix", f"Track {trk + 1}"
            for i, (d, t, tname, color, qp, rp) in enumerate(entries):
                qtime = 80.0 + 1.1 * (best_q - qp) + rng.normal(0, 0.05)   # slower car -> bigger time
                row = {"year": year, "round": rnd, "event_name": ev_name, "location": loc,
                       "event_date": date.date().isoformat(), "abbr": d,
                       "driver_name": f"{d[1:]}. {dict(drivers)[d]}", "team": tname, "team_color": color,
                       "grid": qpos[i], "qpos": qpos[i], "quali_time": round(qtime, 3),
                       "finish": fpos[i], "points": POINTS[fpos[i] - 1] if fpos[i] <= 10 and not dnf[i] else 0,
                       "sprint_points": sprint_pts.get(i, 0), "dnf": int(dnf[i]),
                       "status": "Retired" if dnf[i] else "Finished"}
                if is_up:
                    row.update({"finish": np.nan, "points": np.nan, "sprint_points": np.nan, "dnf": np.nan,
                                "status": ""})
                    if not quali_done:
                        row.update({"grid": np.nan, "qpos": np.nan, "quali_time": np.nan})
                (upcoming if is_up else rows).append(row)
    C.DATA_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=COLUMNS).to_csv(C.RESULTS_CSV, index=False)
    pd.DataFrame(upcoming, columns=COLUMNS).to_csv(C.UPCOMING_CSV, index=False)
    C.SYNTH_FLAG.write_text("demo data - not real F1 results\n")
    return len(rows), len(upcoming)
