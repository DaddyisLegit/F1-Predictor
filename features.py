"""Feature engineering.

Every feature for a race uses ONLY information available before that race
(rolling windows are shifted by one race), so backtests are honest. The one
exception is the qualifying block, which is known on race morning.
"""
import numpy as np
import pandas as pd

import config as C


# ----------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------
def _roll(df, keys, col, n, how="mean", minp=1): # avg finish of driver of past n races
    return df.groupby(keys)[col].transform(lambda s: s.shift().rolling(n, min_periods=minp).agg(how))
"""don't ask me this part but it basically makes a sliding window, shifts on row down so each race
holds the result of prev race and looks at n sized sliding window of the driver finishes"""


def _expanding(df, keys, col, how="mean"):
    return df.groupby(keys)[col].transform(lambda s: getattr(s.shift().expanding(), how)())
"""looks for all prev races"""

def _cum_before(df, keys, col):
    return df.groupby(keys)[col].transform(lambda s: s.shift().fillna(0).cumsum())
"""a running total until prev race"""


def _elo_update(r, pos, k):
    """Pairwise Elo update from a finishing order (lower position = better)."""
    n = len(r)
    if n < 2: # js an edge case
        return r
    expected = 1.0 / (1.0 + 10 ** ((r[None, :] - r[:, None]) / 400.0)) # basically a nxn table with how much probs of a driver beating another one
    score = (pos[:, None] < pos[None, :]).astype(float) + 0.5 * (pos[:, None] == pos[None, :]) # 0=behind , 1=ahead , 0.5=tie - actual rave results
    np.fill_diagonal(expected, 0.5)
    np.fill_diagonal(score, 0.5)
    return r + k * (score - expected).sum(axis=1) / (n - 1) # retard k is in config don't msg me saying what is this


def compute_elo(df):
    """Pre-race driver and team ratings. Teams are rated on their mean finishing position."""
    drv, team = {}, {}
    pre_d = np.full(len(df), C.ELO_START)
    pre_t = np.full(len(df), C.ELO_START)
    last_year = None
    for _, race in df.groupby("race_idx", sort=True):
        year = int(race["year"].iloc[0])
        if last_year is not None and year != last_year:
            keep_t = C.ELO_RETAIN_TEAM_REGS if year in C.REG_CHANGE_YEARS else C.ELO_RETAIN_TEAM
            for a in drv:
                drv[a] = C.ELO_START + (drv[a] - C.ELO_START) * C.ELO_RETAIN_DRIVER
            for t in team:
                team[t] = C.ELO_START + (team[t] - C.ELO_START) * keep_t
        last_year = year

        idx = race.index.values
        names, teams = race["abbr"].values, race["team"].values
        rd = np.array([drv.get(a, C.ELO_START) for a in names])
        rt = np.array([team.get(t, C.ELO_START) for t in teams])
        pre_d[idx], pre_t[idx] = rd, rt
        if race["is_upcoming"].iloc[0]:
            continue

        pos = race["finish"].values.astype(float)
        for a, r in zip(names, _elo_update(rd, pos, C.ELO_K_DRIVER)):
            drv[a] = r
        tm = race.groupby("team")["finish"].mean()
        tn = tm.index.tolist()
        tr = np.array([team.get(t, C.ELO_START) for t in tn])
        for t, r in zip(tn, _elo_update(tr, tm.values.astype(float), C.ELO_K_TEAM)):
            team[t] = r
    return pre_d, pre_t


# ----------------------------------------------------------------------------
# main entry
# ----------------------------------------------------------------------------
def build(raw):
    """raw: history + upcoming rows (column is_upcoming). Returns a feature table."""
    df = raw.copy()
    df["team"] = df["team"].map(C.canon_team)
    df["is_upcoming"] = df["is_upcoming"].fillna(False).astype(bool)
    for c in ("quali_time", "pace_gap_pct", "grid", "qpos", "finish", "dnf"):
        df[c] = pd.to_numeric(df.get(c, np.nan), errors="coerce")
    df = df.sort_values(["year", "round", "abbr"]).reset_index(drop=True)
    df["race_idx"] = df.groupby(["year", "round"]).ngroup()
    hist = ~df["is_upcoming"]
    df["n_cars"] = df.groupby("race_idx")["abbr"].transform("count")
    df["round_no"] = df["round"]

    # ---- cleaning / targets
    for c in ("points", "sprint_points"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    df["tot_pts"] = df["points"] + df["sprint_points"]
    df.loc[hist, "finish"] = df.loc[hist, "finish"].fillna(df.loc[hist, "n_cars"])
    df.loc[hist, "dnf"] = df.loc[hist, "dnf"].fillna(0)
    # pit-lane starts (0) / missing grid -> back of the grid; upcoming rows w/o qualifying stay NaN
    g = df["grid"].replace(0, np.nan)
    df["grid"] = np.where(hist, g.fillna(df["n_cars"]), g)
    df["qpos"] = df["qpos"].fillna(df["grid"])
    df["win"] = np.where(hist, (df["finish"] == 1).astype(float), np.nan)
    df["podium"] = np.where(hist, (df["finish"] <= 3).astype(float), np.nan)
    df["gain"] = df["grid"] - df["finish"]

    best_q = df.groupby("race_idx")["quali_time"].transform("min")
    df["qgap_pct"] = (df["quali_time"] / best_q - 1) * 100

    # ---- reg-era counter
    races = df.drop_duplicates("race_idx")[["race_idx", "year", "location"]].sort_values("race_idx").copy()
    first_year = int(races["year"].min())
    races["era"] = races["year"].map(lambda y: max([r for r in C.REG_CHANGE_YEARS if r <= y], default=first_year))
    races["era_race_idx"] = races.groupby("era").cumcount().clip(upper=40)

    # ---- ratings
    df["elo_drv"], df["elo_team"] = compute_elo(df)
    df["elo_drv_rank"] = df.groupby("race_idx")["elo_drv"].rank(ascending=False, method="min")
    df["elo_team_rank"] = df.groupby("race_idx")["elo_team"].rank(ascending=False, method="min")
    df["elo_gap_top"] = df.groupby("race_idx")["elo_drv"].transform("max") - df["elo_drv"]

    # ---- driver form
    d = "abbr"
    df["drv_form3"] = _roll(df, d, "finish", 3)
    df["drv_form5"] = _roll(df, d, "finish", 5)
    df["drv_form10"] = _roll(df, d, "finish", 10)
    df["drv_pts5"] = _roll(df, d, "tot_pts", 5)
    df["drv_win_rate20"] = _roll(df, d, "win", 20)
    df["drv_pod_rate10"] = _roll(df, d, "podium", 10)
    df["drv_dnf10"] = _roll(df, d, "dnf", 10)
    df["drv_wins5"] = _roll(df, d, "win", 5, "sum")
    df["drv_last_finish"] = df.groupby(d)["finish"].shift()
    df["drv_gain10"] = _roll(df, d, "gain", 10)
    df["drv_qform5"] = _roll(df, d, "qpos", 5)
    df["drv_qgap5"] = _roll(df, d, "qgap_pct", 5)
    df["drv_pace5"] = _roll(df, d, "pace_gap_pct", 5)
    df["form5_rank"] = df.groupby("race_idx")["drv_form5"].rank(method="min")

    # ---- team strength (one row per team per race, then rolled)
    tm = (df.groupby(["race_idx", "team"], as_index=False)
            .agg(year=("year", "first"), location=("location", "first"),
                 t_mean=("finish", "mean"), t_best=("finish", "min"), t_pts=("tot_pts", "sum"),
                 t_win=("win", "max"), t_pod=("podium", "max"), t_qgap=("qgap_pct", "min"),
                 t_pace=("pace_gap_pct", "mean"), t_dnf=("dnf", "mean"))
            .sort_values(["team", "race_idx"]).reset_index(drop=True))
    t = "team"
    tm["team_form5"] = _roll(tm, t, "t_mean", 5)
    tm["team_best5"] = _roll(tm, t, "t_best", 5)
    tm["team_pts3"] = _roll(tm, t, "t_pts", 3)
    tm["team_pts10"] = _roll(tm, t, "t_pts", 10)
    tm["team_wins10"] = _roll(tm, t, "t_win", 10, "sum")
    tm["team_pod10"] = _roll(tm, t, "t_pod", 10)
    tm["team_qgap5"] = _roll(tm, t, "t_qgap", 5)
    tm["team_pace5"] = _roll(tm, t, "t_pace", 5)
    tm["team_dnf10"] = _roll(tm, t, "t_dnf", 10)
    tm["team_qgap_now"] = tm["t_qgap"]
    tm["team_season_pts"] = _cum_before(tm, ["year", t], "t_pts")
    tm["trk_team_avg_finish"] = tm.groupby([t, "location"])["t_mean"].transform(
        lambda s: s.shift().rolling(4, min_periods=1).mean())
    tm["team_rank"] = tm.groupby("race_idx")["team_season_pts"].rank(ascending=False, method="min")
    tm["team_form_rank"] = tm.groupby("race_idx")["team_form5"].rank(method="min")
    tm["team_pts10_rel"] = tm["team_pts10"] / tm.groupby("race_idx")["team_pts10"].transform("max").replace(0, np.nan)
    keep = ["race_idx", "team", "team_form5", "team_best5", "team_pts3", "team_pts10", "team_wins10",
            "team_pod10", "team_qgap5", "team_pace5", "team_dnf10", "team_qgap_now", "team_season_pts",
            "trk_team_avg_finish", "team_rank", "team_form_rank", "team_pts10_rel"]
    df = df.merge(tm[keep], on=["race_idx", "team"], how="left")

    # ---- track features (circuit key = location)
    pole_won = ((df["grid"] == 1) & (df["win"] == 1)).astype(float).where(hist)
    moved = (df["grid"] - df["finish"]).abs().where(hist & (df["dnf"] == 0))
    rl = races.merge(pole_won.groupby(df["race_idx"]).max().rename("pole_won"), left_on="race_idx", right_index=True)
    rl = rl.merge(moved.groupby(df["race_idx"]).mean().rename("move"), left_on="race_idx", right_index=True)
    rl = rl.sort_values("race_idx")
    prev_n = rl.groupby("location").cumcount()
    prev_sum = rl.groupby("location")["pole_won"].transform(lambda s: s.shift().fillna(0).cumsum())
    rl["trk_pole_conv"] = (prev_sum + C.POLE_PRIOR_RATE * C.POLE_PRIOR_STRENGTH) / (prev_n + C.POLE_PRIOR_STRENGTH)
    rl["trk_move"] = rl.groupby("location")["move"].transform(lambda s: s.shift().expanding().mean())
    df = df.merge(rl[["race_idx", "trk_pole_conv", "trk_move", "era_race_idx"]], on="race_idx", how="left")

    dl = ["abbr", "location"]
    df["trk_drv_avg_finish"] = _expanding(df, dl, "finish", "mean")
    df["trk_drv_best"] = _expanding(df, dl, "finish", "min")
    df["trk_drv_wins"] = _expanding(df, dl, "win", "sum").fillna(0)
    df["trk_drv_starts"] = df.groupby(dl).cumcount()

    # ---- championship state before the race
    ys = ["year", "abbr"]
    df["drv_season_pts"] = _cum_before(df, ys, "tot_pts")
    df["drv_season_wins"] = _cum_before(df, ys, "win")
    df["season_rank"] = df.groupby("race_idx")["drv_season_pts"].rank(ascending=False, method="min")
    df["pts_gap_leader"] = df.groupby("race_idx")["drv_season_pts"].transform("max") - df["drv_season_pts"]
    tot = df.groupby("race_idx")["drv_season_pts"].transform("sum").replace(0, np.nan)
    df["pts_share"] = df["drv_season_pts"] / tot

    # ---- qualifying block (known on race morning)
    df["grid_rank"] = df.groupby("race_idx")["grid"].rank(method="min")
    df["is_pole"] = (df["grid"] == 1).astype(float).where(df["grid"].notna())
    df["front_row"] = (df["grid"] <= 2).astype(float).where(df["grid"].notna())
    df["grid_vs_form"] = df["grid"] - df["drv_form5"]
    df["grid_vs_elo_rank"] = df["grid"] - df["elo_drv_rank"]
    df["pole_x_conv"] = df["is_pole"] * df["trk_pole_conv"]
    return df


# ----------------------------------------------------------------------------
# feature sets
# ----------------------------------------------------------------------------
FEATS_BASE = [
    "drv_form3", "drv_form5", "drv_form10", "drv_pts5", "drv_win_rate20", "drv_pod_rate10", "drv_dnf10",
    "drv_wins5", "drv_last_finish", "drv_gain10", "drv_qform5", "drv_qgap5", "drv_pace5", "form5_rank",
    "team_form5", "team_best5", "team_pts3", "team_pts10", "team_pts10_rel", "team_wins10", "team_pod10",
    "team_qgap5", "team_pace5", "team_dnf10", "team_season_pts", "team_rank", "team_form_rank",
    "trk_drv_avg_finish", "trk_drv_best", "trk_drv_wins", "trk_drv_starts", "trk_team_avg_finish",
    "trk_pole_conv", "trk_move",
    "drv_season_pts", "drv_season_wins", "season_rank", "pts_gap_leader", "pts_share",
    "elo_drv", "elo_team", "elo_drv_rank", "elo_team_rank", "elo_gap_top",
    "era_race_idx", "round_no",
]
FEATS_QUALI = [
    "grid", "qpos", "grid_rank", "qgap_pct", "team_qgap_now", "is_pole", "front_row",
    "grid_vs_form", "grid_vs_elo_rank", "pole_x_conv",
]
FEATS_FULL = FEATS_BASE + FEATS_QUALI


def usable(df, feats):
    """Drop features that are entirely empty (e.g. pace when --with-pace was not used)."""
    return [f for f in feats if f in df.columns and df[f].notna().any()]