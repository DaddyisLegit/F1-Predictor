"""Models, walk-forward backtest, metrics, feature importance and next-race prediction.

Two targets (win, podium) x two feature sets:
  * "full"  - after qualifying (grid + quali pace known)
  * "preq"  - before qualifying (form, car strength, track history only)
Each target is an average of a gradient-boosting model and a regularised logistic
regression; probabilities are then normalised inside each race (winners sum to 1,
podium probabilities sum to 3).
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import config as C
import features as F


# ----------------------------------------------------------------------------
# estimator
# ----------------------------------------------------------------------------
class Blend:
    def __init__(self, feats, seed=0):
        self.feats = list(feats)
        self.hgb = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.08, max_iter=110, l2_regularization=2.0, min_samples_leaf=30, random_state=seed)
        self.lr = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.3, max_iter=3000))

    def fit(self, X, y, w):
        self.hgb.fit(X[self.feats], y, sample_weight=w)
        self.lr.fit(X[self.feats], y, logisticregression__sample_weight=w)
        return self

    def predict(self, X):
        return 0.5 * (self.hgb.predict_proba(X[self.feats])[:, 1] + self.lr.predict_proba(X[self.feats])[:, 1])


def recency_weights(race_idx, half_life):
    age = race_idx.max() - race_idx
    return np.power(0.5, age / float(half_life)).values


def normalise_win(race_idx, p):
    s = pd.Series(np.asarray(p), index=race_idx.index)
    return (s / s.groupby(race_idx).transform("sum")).values


def normalise_podium(race_idx, p, k=3):
    s = pd.Series(np.asarray(p, dtype=float), index=race_idx.index)
    out = s.copy()
    for _, idx in race_idx.groupby(race_idx).groups.items():
        v = s.loc[idx].values.copy()
        for _ in range(25):
            v = np.clip(v * (k / v.sum()), 0, 1)
        out.loc[idx] = v
    return out.values


class RaceModel:
    def __init__(self, feats):
        self.feats_req = list(feats)

    def fit(self, train, half_life=C.HALF_LIFE_RACES):
        self.feats = F.usable(train, self.feats_req)
        w = recency_weights(train["race_idx"], half_life)
        self.win = Blend(self.feats).fit(train, train["win"].values, w)
        self.pod = Blend(self.feats).fit(train, train["podium"].values, w)
        return self

    def predict(self, df):
        return pd.DataFrame({
            "p_win": normalise_win(df["race_idx"], self.win.predict(df)),
            "p_podium": normalise_podium(df["race_idx"], self.pod.predict(df)),
        }, index=df.index)


# ----------------------------------------------------------------------------
# walk-forward backtest
# ----------------------------------------------------------------------------
def walk_forward(df, test_from_year, retrain_every=3, half_life=C.HALF_LIFE_RACES, log=print):
    """Predict each race using only earlier races; refit every `retrain_every` races."""
    hist = df[~df["is_upcoming"]]
    test_races = sorted(hist.loc[hist["year"] >= test_from_year, "race_idx"].unique())
    out, full, preq = [], None, None
    for i, ridx in enumerate(test_races):
        if i % retrain_every == 0:
            train = hist[hist["race_idx"] < ridx]
            if train["race_idx"].nunique() < 30:
                continue
            full = RaceModel(F.FEATS_FULL).fit(train, half_life)
            preq = RaceModel(F.FEATS_BASE).fit(train, half_life)
            log(f"    backtest: refit before race {i + 1}/{len(test_races)}")
        if full is None:
            continue
        test = hist[hist["race_idx"] == ridx]
        pf, pp = full.predict(test), preq.predict(test)
        rec = test[["race_idx", "year", "round", "event_name", "location", "abbr", "team", "grid",
                    "win", "podium", "season_rank", "elo_drv_rank", "drv_last_finish"]].copy()
        rec["pw_full"], rec["pp_full"] = pf["p_win"], pf["p_podium"]
        rec["pw_preq"], rec["pp_preq"] = pp["p_win"], pp["p_podium"]
        out.append(rec)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def race_scores(bt):
    """One row per backtested race."""
    rows = []
    for ridx, r in bt.groupby("race_idx"):
        winner = r[r["win"] == 1]
        if winner.empty:
            continue
        w = winner.iloc[0]
        row = {"race_idx": ridx, "year": int(w["year"]), "round": int(w["round"]),
               "event": w["event_name"], "winner": w["abbr"], "n": len(r)}
        for tag in ("full", "preq"):
            p = r[f"pw_{tag}"]
            ranked = r.assign(_p=p).sort_values("_p", ascending=False)
            pw = float(max(w[f"pw_{tag}"], 1e-4))
            y = (r["win"] == 1).astype(float)
            row[f"top1_{tag}"] = float(ranked.iloc[0]["abbr"] == w["abbr"])
            row[f"top3_{tag}"] = float(w["abbr"] in ranked.head(3)["abbr"].values)
            row[f"logloss_{tag}"] = -np.log(pw)
            row[f"brier_{tag}"] = float(((p - y) ** 2).sum())
            pod = r.sort_values(f"pp_{tag}", ascending=False).head(3)
            row[f"podium_hits_{tag}"] = float(pod["podium"].sum())
        row["top1_pole"] = float(r.sort_values("grid").iloc[0]["abbr"] == w["abbr"])
        lead = r[r["season_rank"] == r["season_rank"].min()]
        row["top1_leader"] = float(w["abbr"] in lead["abbr"].values) if r["season_rank"].nunique() > 1 else np.nan
        row["top1_prev"] = float(w["drv_last_finish"] == 1)
        row["top1_elo"] = float(r.sort_values("elo_drv_rank").iloc[0]["abbr"] == w["abbr"])
        row["logloss_uniform"] = float(np.log(len(r)))
        rows.append(row)
    return pd.DataFrame(rows)


def summarise(scores):
    cols = [c for c in scores.columns if c.startswith(("top1_", "top3_", "logloss_", "brier_", "podium_hits_"))]
    per_year = scores.groupby("year")[cols + ["race_idx"]].agg({**{c: "mean" for c in cols}, "race_idx": "count"})
    per_year = per_year.rename(columns={"race_idx": "races"})
    overall = scores[cols].mean().to_frame().T
    overall["races"] = len(scores)
    overall.index = ["all"]
    return pd.concat([per_year, overall])


# ----------------------------------------------------------------------------
# importance + prediction
# ----------------------------------------------------------------------------
def feature_importance(df, test_year, half_life=C.HALF_LIFE_RACES, n_repeats=5):
    """Permutation importance of the win model on a held-out season (log-loss based)."""
    hist = df[~df["is_upcoming"]]
    train, test = hist[hist["year"] < test_year], hist[hist["year"] == test_year]
    if train["race_idx"].nunique() < 30 or test.empty:
        return None
    m = RaceModel(F.FEATS_FULL).fit(train, half_life)
    res = permutation_importance(m.win.hgb, test[m.feats], test["win"].values, scoring="neg_log_loss",
                                 n_repeats=n_repeats, random_state=0)
    return pd.Series(res.importances_mean, index=m.feats).sort_values(ascending=False)


def predict_upcoming(df, half_life=C.HALF_LIFE_RACES):
    """Train on every completed race and forecast the upcoming one."""
    up = df[df["is_upcoming"]]
    if up.empty:
        return None, None
    hist = df[~df["is_upcoming"]]
    quali_done = bool(up["grid"].notna().all())
    mode = "after qualifying" if quali_done else "before qualifying"
    m = RaceModel(F.FEATS_FULL if quali_done else F.FEATS_BASE).fit(hist, half_life)
    pred = m.predict(up)
    out = up[["year", "round", "event_name", "location", "abbr", "driver_name", "team", "team_color", "grid",
              "season_rank", "drv_season_pts", "elo_drv", "elo_team", "drv_form5", "trk_drv_avg_finish",
              "trk_drv_wins", "trk_drv_starts"]].join(pred)
    return out.sort_values("p_win", ascending=False).reset_index(drop=True), mode