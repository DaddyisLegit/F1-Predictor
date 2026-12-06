#!/usr/bin/env python3
"""F1 race-winner forecaster: update data -> features -> backtest -> forecast -> charts + report.

    python run.py                  # normal run (downloads new races, forecasts the next one)
    python run.py --with-pace      # also add race pace from lap data (slow the first time)
    python run.py --no-backtest    # skip the walk-forward backtest (much faster)
    python run.py --offline        # use cached CSVs only, no network
    python run.py --demo           # try everything on generated demo data (no network needed)
"""
import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import config as C

warnings.filterwarnings("ignore")


def parse():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", type=int, default=2018, help="first season to load (default 2018)")
    ap.add_argument("--refresh", action="store_true", help="re-download all races")
    ap.add_argument("--offline", action="store_true", help="use cached CSVs only")
    ap.add_argument("--with-pace", action="store_true", help="add race-pace features from lap data (slow once)")
    ap.add_argument("--no-backtest", action="store_true")
    ap.add_argument("--backtest-from", type=int, default=None, help="first season to backtest")
    ap.add_argument("--retrain-every", type=int, default=3, help="backtest refit interval in races (1 = exact, slow)")
    ap.add_argument("--half-life", type=int, default=C.HALF_LIFE_RACES, help="recency weighting, in races")
    ap.add_argument("--demo", action="store_true", help="run on generated demo data")
    ap.add_argument("--demo-quali", action="store_true", help="demo: pretend qualifying has happened")
    return ap.parse_args()


def main():
    a = parse()
    import data
    if a.demo:
        import synth
        C.set_dirs(C.ROOT / "data_demo", C.ROOT / "output_demo")
        n, _ = synth.generate(quali_done=a.demo_quali)
        print(f"Demo mode: generated {n} fake driver-race rows in {C.DATA_DIR}")
        a.offline = True

    if not a.offline:
        print("Updating race data from FastF1 (first run takes a few minutes)...")
        hist = data.update_history(a.start, refresh=a.refresh)
        if a.with_pace:
            print("Adding race pace from lap data...")
            data.update_pace(hist)
        data.fetch_upcoming(hist)
    hist, up = data.load_history(), data.load_upcoming()
    if hist is None:
        sys.exit("No race data found. Run without --offline (needs internet) or try --demo.")
    hist = hist[hist["year"] >= a.start]

    import features as F
    import model as M
    import plots
    import report

    raw = pd.concat([hist.assign(is_upcoming=False)] + ([up.assign(is_upcoming=True)] if up is not None else []),
                    ignore_index=True)
    print(f"Building features for {raw[['year', 'round']].drop_duplicates().shape[0]} races...")
    df = F.build(raw)
    done = df[~df["is_upcoming"]]
    first_year, last_year = int(done["year"].min()), int(done["year"].max())

    bt = summary = None
    if not a.no_backtest:
        start = a.backtest_from or max(first_year + 2, last_year - 3)
        print(f"Walk-forward backtest from {start} (refit every {a.retrain_every} races)...")
        bt = M.walk_forward(df, start, a.retrain_every, a.half_life, log=lambda *x: None)
        if len(bt):
            scores = M.race_scores(bt)
            summary = M.summarise(scores)
            C.OUT_DIR.mkdir(parents=True, exist_ok=True)
            scores.to_csv(C.OUT_DIR / "backtest_by_race.csv", index=False)
            summary.to_csv(C.OUT_DIR / "backtest_summary.csv")
            s = summary.loc["all"]
            print(f"  winner called right: model {s['top1_full']:.0%} after quali / {s['top1_preq']:.0%} before quali"
                  f"  |  pole sitter {s['top1_pole']:.0%}  champ. leader {s['top1_leader']:.0%}"
                  f"  |  {int(s['races'])} races")
        else:
            print("  not enough history for a backtest; use an earlier --start")

    imp = imp_year = None
    yrs = done.groupby("year")["round"].nunique()
    cands = [y for y in yrs.index if yrs[y] >= 10 and y >= first_year + 2]
    if cands and not a.no_backtest:
        imp_year = max(cands)
        imp = M.feature_importance(df, imp_year, a.half_life)

    pred, mode = (None, None)
    if up is not None:
        pred, mode = M.predict_upcoming(df, a.half_life)
    if pred is not None:
        C.OUT_DIR.mkdir(parents=True, exist_ok=True)
        pred.to_csv(C.OUT_DIR / "predictions.csv", index=False)
        print(f"\n{pred['event_name'].iloc[0]} {int(pred['year'].iloc[0])}: forecast {mode}")
        for _, r in pred.head(10).iterrows():
            g = f"P{int(r['grid'])}" if pd.notna(r["grid"]) else "  -"
            print(f"  {r['driver_name'][:22]:<22} {r['team'][:18]:<18} grid {g:>3}   win {r['p_win']:6.1%}   podium {r['p_podium']:4.0%}")
    else:
        print("No upcoming race found in the calendar; charts will show the latest completed state.")

    print("\nDrawing charts...")
    images = plots.make_all(df, pred, mode, bt, summary, imp, imp_year, C.OUT_DIR)
    # Season table for the web dashboard (latest season only)
    season = done[done["year"] == last_year]
    season_table = (season.groupby("abbr")
                    .agg(pts=("tot_pts", "sum"), wins=("win", "sum"), team=("team", "last"),
                         team_color=("team_color", "last"), driver_name=("driver_name", "last"))
                    .sort_values("pts", ascending=False))
    season_table = season_table.set_index("driver_name")
    meta = {"synthetic": C.SYNTH_FLAG.exists(), "n_races": int(done["race_idx"].nunique()),
            "first_year": first_year, "last_year": last_year, "season_table": season_table}
    path = report.build(C.OUT_DIR, images, pred, mode, summary, meta)
    dash_path = report.build_dashboard(C.OUT_DIR, pred, mode, summary, meta)
    print(f"\nDone. Open {path} (legacy) or {dash_path} (modern dashboard)")
    print(f"Charts and CSVs are in {C.OUT_DIR}")

    # regenerate PITWALL site
    try:
        import build_site
        build_site.build()
        print(f"PITWALL site: index.html")
    except Exception as e:
        print(f"  (index.html not built: {e})")


if __name__ == "__main__":
    main()