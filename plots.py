"""Charts (matplotlib -> PNG). One question per chart, direct labels, quiet grid,
team colour = team identity (names are always written out, never colour-only)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

import config as C

INK, INK2, MUTED, GRID = "#1f2430", "#5b6270", "#9aa1ad", "#e8eaee"
ACCENT, ACCENT_LIGHT = "#2f5fd0", "#9db6ee"
NEUTRALS = ["#6b7280", "#9ca3af", "#cfd3da"]

plt.rcParams.update({
    "font.family": "sans-serif", "font.size": 10, "text.color": INK,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 12,
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
})

NICE = {
    "qgap_pct": "Qualifying gap to pole", "grid": "Grid position", "grid_vs_form": "Grid vs recent form",
    "grid_rank": "Grid rank", "qpos": "Qualifying position", "team_qgap_now": "Team's quali gap (this race)",
    "is_pole": "Starts on pole", "front_row": "Starts on front row", "pole_x_conv": "Pole x circuit conversion",
    "grid_vs_elo_rank": "Grid vs driver rating rank",
    "drv_form3": "Driver form (last 3)", "drv_form5": "Driver form (last 5)", "drv_form10": "Driver form (last 10)",
    "drv_pts5": "Driver points (last 5)", "drv_win_rate20": "Driver win rate (last 20)",
    "drv_pod_rate10": "Driver podium rate (last 10)", "drv_dnf10": "Driver DNF rate (last 10)",
    "drv_wins5": "Driver wins (last 5)", "drv_last_finish": "Driver's last finish",
    "drv_gain10": "Places gained (last 10)", "drv_qform5": "Driver quali form (last 5)",
    "drv_qgap5": "Driver quali gap (last 5)", "drv_pace5": "Driver race pace gap (last 5)",
    "form5_rank": "Form rank in field",
    "team_form5": "Team form (last 5)", "team_best5": "Team best finish (last 5)", "team_pts3": "Team points (last 3)",
    "team_pts10": "Team points (last 10)", "team_pts10_rel": "Team points vs best team",
    "team_wins10": "Team wins (last 10)", "team_pod10": "Team podium rate (last 10)",
    "team_qgap5": "Team quali gap (last 5)", "team_pace5": "Team race pace gap (last 5)",
    "team_dnf10": "Team DNF rate (last 10)", "team_season_pts": "Team season points", "team_rank": "Team standing",
    "team_form_rank": "Team form rank",
    "trk_drv_avg_finish": "Driver's avg finish at circuit", "trk_drv_best": "Driver's best finish at circuit",
    "trk_drv_wins": "Driver's wins at circuit", "trk_drv_starts": "Driver's starts at circuit",
    "trk_team_avg_finish": "Team's recent finish at circuit", "trk_pole_conv": "Pole -> win rate at circuit",
    "trk_move": "Overtaking at circuit",
    "drv_season_pts": "Driver season points", "drv_season_wins": "Driver season wins",
    "season_rank": "Championship position", "pts_gap_leader": "Points behind leader", "pts_share": "Share of points",
    "elo_drv": "Driver rating", "elo_team": "Team rating", "elo_drv_rank": "Driver rating rank",
    "elo_team_rank": "Team rating rank", "elo_gap_top": "Rating gap to best driver",
    "era_race_idx": "Races into regulation era", "round_no": "Round of season",
}


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def hexc(v, fallback="#8a8f98"):
    """Team colour from FastF1 ('3671C6') -> '#3671C6'; very light colours are greyed so they show on white."""
    if not isinstance(v, str) or len(v.strip("#")) != 6:
        return fallback
    h = "#" + v.strip("#")
    try:
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    except ValueError:
        return fallback
    return fallback if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.82 else h


def surname(name):
    s = str(name).split()
    return s[-1] if s else str(name)


def heading(ax, title, sub=None):
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=24 if sub else 10)
    if sub:
        ax.text(0, 1.025, sub, transform=ax.transAxes, color=INK2, fontsize=9.5, va="bottom")


def save(fig, name, out_dir):
    path = out_dir / name
    fig.savefig(path, dpi=165, bbox_inches="tight")
    plt.close(fig)
    return path


def spread(ys, gap):
    """Nudge label y-positions apart so end-of-line labels never overlap."""
    ys = np.asarray(ys, float)
    out = ys.copy()
    order = np.argsort(-ys)
    for a, b in zip(order[:-1], order[1:]):
        if out[a] - out[b] < gap:
            out[b] = out[a] - gap
    return out


def _season(hist):
    year = int(hist["year"].max())
    return year, hist[hist["year"] == year]


def _cur_info(season):
    last = season[season["round"] == season["round"].max()].iloc[0]
    return int(last["round"]), str(last["event_name"])


# ----------------------------------------------------------------------------
# charts
# ----------------------------------------------------------------------------
def standings(hist, out_dir, kind="driver", top=16):
    year, season = _season(hist)
    rnd, event = _cur_info(season)
    key = "abbr" if kind == "driver" else "team"
    agg = season.groupby(key).agg(pts=("tot_pts", "sum"), wins=("win", "sum"), team=("team", "last"),
                                  color=("team_color", "last"), name=("driver_name", "last"))
    agg = agg.sort_values("pts", ascending=False).head(top)
    labels = [surname(n) if kind == "driver" else k for k, n in zip(agg.index, agg["name"])]
    fig, ax = plt.subplots(figsize=(8.4, 0.36 * len(agg) + 1.5))
    y = np.arange(len(agg))
    ax.barh(y, agg["pts"], height=0.62, color=[hexc(c) for c in agg["color"]])
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, agg["pts"].max() * (1.42 if kind == "driver" else 1.2))
    ax.grid(axis="x")
    ax.tick_params(axis="y", length=0)
    for yi, (p, w, t) in enumerate(zip(agg["pts"], agg["wins"], agg["team"])):
        wins = f"{int(w)} win{'s' if int(w) != 1 else ''}" if w > 0 else ""
        extra = "  ·  ".join(x for x in (wins, t if kind == "driver" else "") if x)
        val = f"{p:g}"
        ax.annotate(val, (p, yi), xytext=(5, 0), textcoords="offset points", va="center", fontsize=9.5,
                    fontweight="bold")
        if extra:    # offset in points so 2-, 3- and 4-digit totals never touch the note
            ax.annotate(extra, (p, yi), xytext=(12 + 7 * len(val), 0), textcoords="offset points", va="center",
                        fontsize=8.5, color=INK2)
    name = "Drivers'" if kind == "driver" else "Constructors'"
    heading(ax, f"{name} championship {year}", f"After round {rnd}, {event} (race + sprint points)")
    return save(fig, f"standings_{kind}s.png", out_dir)


def points_progression(hist, out_dir, top=8):
    year, season = _season(hist)
    rounds = sorted(season["round"].unique())
    piv = season.pivot_table(index="round", columns="abbr", values="tot_pts", aggfunc="sum").reindex(rounds).fillna(0)
    cum = piv.cumsum()
    cum.loc[0] = 0
    cum = cum.sort_index()
    best = cum.iloc[-1].sort_values(ascending=False).head(top).index.tolist()
    info = season.groupby("abbr").agg(team=("team", "last"), color=("team_color", "last"), name=("driver_name", "last"))
    fig, ax = plt.subplots(figsize=(9.4, 5.2))
    seen = {}
    ends = []
    for a in best:
        t = info.loc[a, "team"]
        seen[t] = seen.get(t, 0) + 1
        ls = "-" if seen[t] == 1 else (0, (4, 2))
        col = hexc(info.loc[a, "color"])
        ax.plot(cum.index, cum[a], color=col, lw=2, ls=ls, solid_capstyle="round")
        ax.scatter([cum.index[-1]], [cum[a].iloc[-1]], s=22, color=col, zorder=3, edgecolor="white", linewidth=1.2)
        ends.append((cum[a].iloc[-1], surname(info.loc[a, "name"])))
    ys = spread([e[0] for e in ends], cum.values.max() * 0.045)
    for (_, nm), yy in zip(ends, ys):
        ax.text(cum.index[-1] + 0.35, yy, nm, va="center", fontsize=9.5)
    ax.set_xlim(0, cum.index[-1] + 3.2)
    ax.set_xticks(cum.index[1:])
    ax.set_xlabel("Round")
    ax.set_ylabel("Points")
    ax.grid(axis="y")
    heading(ax, f"How the {year} title fight developed",
            "Cumulative points; team colours, dashed line = a team's second driver")
    return save(fig, "points_progression.png", out_dir)


def win_probabilities(pred, mode, out_dir, top=10):
    p = pred.head(top).copy()
    n = len(p)
    y = np.arange(n)
    names = [f"{surname(d)}" + (f"  P{int(g)}" if pd.notna(g) else "") for d, g in zip(p["driver_name"], p["grid"])]
    cols = [hexc(c) for c in p["team_color"]]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 0.42 * n + 1.7), sharey=True,
                                 gridspec_kw={"width_ratios": [1, 1], "wspace": 0.2})
    for ax, col, ttl, lim in ((a1, "p_win", "Win", p["p_win"].max() * 1.25), (a2, "p_podium", "Podium", 1.0)):
        ax.barh(y, p[col], height=0.62, color=cols)
        ax.set_xlim(0, lim)
        ax.grid(axis="x")
        ax.set_title(ttl + " probability", loc="left", fontsize=10.5, color=INK2, pad=6)
        ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
        ax.tick_params(axis="y", length=0)
        for yi, v in enumerate(p[col]):
            ax.text(v + lim * 0.012, yi, f"{v:.1%}" if v < 0.1 else f"{v:.0%}", va="center", fontsize=9.5,
                    fontweight="bold" if col == "p_win" else "normal")
    a1.set_yticks(y, names)
    a1.invert_yaxis()
    ev = p["event_name"].iloc[0]
    fig.suptitle(f"{ev} {int(p['year'].iloc[0])}: forecast {mode}", x=0.125, ha="left", y=1.06,
                 fontsize=13, fontweight="bold")
    fig.text(0.125, 1.0, "Win probabilities sum to 100% over the grid, podium probabilities to 300%. P = grid slot.",
             color=INK2, fontsize=9.5)
    return save(fig, "win_probabilities.png", out_dir)


def track_history(hist, pred, out_dir, top=10):
    loc = pred["location"].iloc[0]
    past = hist[hist["location"] == loc]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.2, 4.6), gridspec_kw={"width_ratios": [1.15, 1], "wspace": 0.35})
    # left: how the favourites have done here
    p = pred.head(top)
    ys = np.arange(len(p))
    for yi, (_, r) in enumerate(p.iterrows()):
        col = hexc(r["team_color"])
        if r["trk_drv_starts"] and r["trk_drv_starts"] > 0 and pd.notna(r["trk_drv_avg_finish"]):
            a1.hlines(yi, 1, r["trk_drv_avg_finish"], color=col, lw=2)
            a1.scatter([r["trk_drv_avg_finish"]], [yi], s=46, color=col, zorder=3, edgecolor="white", linewidth=1.2)
            w = int(r["trk_drv_wins"])
            a1.text(r["trk_drv_avg_finish"] + 0.5, yi,
                    f"P{r['trk_drv_avg_finish']:.1f}  ·  {int(r['trk_drv_starts'])} starts" + (f"  ·  {w} win{'s' if w != 1 else ''}" if w else ""),
                    va="center", fontsize=8.5, color=INK2)
        else:
            a1.text(1.2, yi, "no previous start here", va="center", fontsize=8.5, color=MUTED)
    a1.set_yticks(ys, [surname(n) for n in p["driver_name"]])
    a1.invert_yaxis()
    a1.set_xlim(1, 20)
    a1.set_xlabel("Average finishing position here (1 = best)")
    a1.grid(axis="x")
    a1.tick_params(axis="y", length=0)
    heading(a1, "How the favourites have done here", f"{loc}: average finish of the top {len(p)} forecast drivers")
    # right: past winners and where they started
    w = past[past["win"] == 1].sort_values("race_idx")
    if len(w):
        xs = np.arange(len(w))
        a2.vlines(xs, 1, w["grid"], color=GRID, lw=1.5)
        a2.scatter(xs, w["grid"], s=70, color=[hexc(c) for c in w["team_color"]], zorder=3, edgecolor="white", linewidth=1.5)
        many = len(w) > 7
        for x, (_, r) in zip(xs, w.iterrows()):
            a2.text(x, r["grid"] - 0.5, r["abbr"], ha="center", va="bottom", fontsize=8 if many else 8.5,
                    rotation=90 if many else 0)
        a2.set_xticks(xs, [str(int(y)) for y in w["year"]], rotation=45 if len(w) > 7 else 0)
        a2.set_ylim(max(w["grid"].max() + 1, 4), -1.6 if many else -0.2)
        a2.set_yticks(sorted(set([1] + list(range(2, int(w["grid"].max()) + 2, 2)))))
        a2.set_ylabel("Winner's grid slot")
        a2.grid(axis="y")
        heading(a2, "Past winners here", f"Where each winner started ({len(w)} races in the data)")
    else:
        a2.axis("off")
        a2.text(0.0, 0.6, "No earlier race at this circuit\nin the loaded data (new venue?).", color=INK2, fontsize=10)
        heading(a2, "Past winners here")
    return save(fig, "track_history.png", out_dir)


def recent_form(hist, out_dir, n_races=8, top=12):
    year, season = _season(hist)
    races = sorted(hist["race_idx"].unique())[-n_races:]
    sub = hist[hist["race_idx"].isin(races)]
    order = season.groupby("abbr")["tot_pts"].sum().sort_values(ascending=False)
    drivers = [d for d in order.index if d in set(sub["abbr"])][:top]
    meta = sub.sort_values("race_idx").drop_duplicates("race_idx")
    cmap = LinearSegmentedColormap.from_list("seq", ["#eef2fb", "#1b3f94"])
    fig, ax = plt.subplots(figsize=(0.82 * len(races) + 2.2, 0.42 * len(drivers) + 1.8))
    names = sub.groupby("abbr")["driver_name"].last()
    for i, d in enumerate(drivers):
        for j, ridx in enumerate(races):
            r = sub[(sub["abbr"] == d) & (sub["race_idx"] == ridx)]
            if r.empty:
                fc, txt, tc = "#ffffff", "–", MUTED
            elif r["dnf"].iloc[0] == 1:
                fc, txt, tc = "#e9ebef", "DNF", INK2
            else:
                pos = int(r["finish"].iloc[0])
                v = 1 - min(pos - 1, 19) / 19
                fc, txt = cmap(v), str(pos)
                tc = "white" if v > 0.55 else INK
            ax.add_patch(Rectangle((j + 0.03, i + 0.03), 0.94, 0.94, facecolor=fc, edgecolor="none"))
            ax.text(j + 0.5, i + 0.52, txt, ha="center", va="center", fontsize=9, color=tc,
                    fontweight="bold" if txt in ("1", "2", "3") else "normal")
    ax.set_xlim(0, len(races))
    ax.set_ylim(len(drivers), 0)
    ax.set_xticks(np.arange(len(races)) + 0.5, [str(l)[:11] for l in meta["location"]], rotation=35, ha="right")
    ax.set_yticks(np.arange(len(drivers)) + 0.5, [surname(names[d]) for d in drivers])
    ax.xaxis.tick_top()
    plt.setp(ax.get_xticklabels(), rotation=35, ha="left")
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    ax.set_title(f"Recent form, last {len(races)} races", loc="left", fontsize=13, fontweight="bold", pad=92)
    ax.annotate("Finishing position; darker = better. Drivers ordered by season points.", xy=(0, 1),
                xycoords="axes fraction", xytext=(0, 70), textcoords="offset points", color=INK2, fontsize=9.5)
    return save(fig, "recent_form.png", out_dir)


def team_strength(df, out_dir, last_races=48):
    cur = df[df["is_upcoming"]]
    teams = cur["team"].unique().tolist()
    tr = (df.drop_duplicates(["race_idx", "team"])[["race_idx", "year", "team", "elo_team", "team_qgap5", "team_pace5", "team_color"]]
            .sort_values("race_idx"))
    tr = tr[tr["team"].isin(teams) & (tr["race_idx"] >= df["race_idx"].max() - last_races)]
    colors = df.dropna(subset=["team_color"]).groupby("team")["team_color"].last()
    latest = cur.drop_duplicates("team").set_index("team")
    panels = ["elo"]
    if latest["team_qgap5"].notna().any():
        panels.append("qgap")
    if latest["team_pace5"].notna().any():
        panels.append("pace")
    fig, axes = plt.subplots(1, len(panels), figsize=(5.2 + 3.1 * (len(panels) - 1) + 3.6, 5.0),
                             gridspec_kw={"width_ratios": [2.6] + [1] * (len(panels) - 1), "wspace": 0.62})
    axes = np.atleast_1d(axes)
    a = axes[0]
    ends = []
    for t, g in tr.groupby("team"):
        col = hexc(colors.get(t))
        a.plot(g["race_idx"], g["elo_team"], color=col, lw=2, solid_capstyle="round")
        ends.append((g["elo_team"].iloc[-1], t, col))
    gap = (tr["elo_team"].max() - tr["elo_team"].min()) * 0.05
    ys = spread([e[0] for e in ends], gap)
    xmax = tr["race_idx"].max()
    for (_, t, _), yy in zip(ends, ys):
        a.text(xmax + 0.8, yy, t, va="center", fontsize=9)
    firsts = tr.groupby("year")["race_idx"].min()
    for yv, x0 in firsts.items():
        if x0 > tr["race_idx"].min():
            a.axvline(x0 - 0.5, color=GRID, lw=1)
        a.text(x0 + 0.3, 0.015, str(int(yv)), color=MUTED, fontsize=9, va="bottom", transform=a.get_xaxis_transform())
    a.set_xlim(tr["race_idx"].min(), xmax + 11)
    a.set_xticks([])
    a.set_ylabel("Team rating (Elo from finishing order)")
    a.grid(axis="y")
    heading(a, "Who has the best car right now?", "Team rating over the most recent races")
    labels = {"qgap": ("team_qgap5", "Qualifying deficit to pole (%), last 5", "Quali pace"),
              "pace": ("team_pace5", "Race pace deficit (%), last 5", "Race pace")}
    for ax, k in zip(axes[1:], panels[1:]):
        col, xl, ttl = labels[k]
        v = latest[col].dropna().sort_values()
        ax.barh(np.arange(len(v)), v.values, height=0.62, color=[hexc(colors.get(t)) for t in v.index])
        ax.set_yticks(np.arange(len(v)), v.index)
        ax.invert_yaxis()
        ax.set_xlabel(xl, fontsize=8.5)
        ax.grid(axis="x")
        ax.tick_params(axis="y", length=0, labelsize=8.5)
        for yi, val in enumerate(v.values):
            ax.text(val + v.max() * 0.015, yi, f"{val:.2f}", va="center", fontsize=8.5, color=INK2)
        ax.set_xlim(min(0, v.min() * 1.25), max(v.max() * 1.2, 0.1))   # race-pace gap can dip slightly below 0
        heading(ax, ttl, "lower = faster")
    return save(fig, "team_strength.png", out_dir)


def backtest_accuracy(summary, out_dir):
    series = [("top1_full", "Model, after qualifying", ACCENT), ("top1_preq", "Model, before qualifying", ACCENT_LIGHT),
              ("top1_pole", "Pole sitter wins", NEUTRALS[0]), ("top1_leader", "Championship leader wins", NEUTRALS[1]),
              ("top1_prev", "Last race's winner repeats", NEUTRALS[2])]
    groups = [str(i) for i in summary.index]
    x = np.arange(len(groups))
    w = 0.17
    fig, ax = plt.subplots(figsize=(10.6, 4.8))
    for k, (col, lab, c) in enumerate(series):
        vals = summary[col].values
        ax.bar(x + (k - 2) * (w + 0.02), vals, width=w, color=c, label=lab)
        ax.text(x[-1] + (k - 2) * (w + 0.02), vals[-1] + 0.008, f"{vals[-1]:.0%}", ha="center", fontsize=8,
                color=INK, fontweight="bold" if k < 2 else "normal")
    ax.set_xticks(x, [f"{g}\n({int(n)} races)" if g != "all" else f"All\n({int(n)} races)" for g, n in zip(groups, summary["races"])])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_ylim(0, max(0.6, summary[[s[0] for s in series]].max().max() * 1.2))
    ax.grid(axis="y")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=3, frameon=False, fontsize=8.5)
    heading(ax, "Backtest: how often is the predicted winner right?",
            "Walk-forward: each race predicted using only earlier races. Random guessing is about 5%.")
    return save(fig, "backtest_accuracy.png", out_dir)


def calibration(bt, out_dir):
    edges = [0, 0.02, 0.05, 0.1, 0.2, 0.35, 0.55, 1.0001]
    fig, ax = plt.subplots(figsize=(5.6, 5.4))
    top = 0.0
    for col, lab, c, m in (("pw_full", "After qualifying", ACCENT, "o"), ("pw_preq", "Before qualifying", ACCENT_LIGHT, "s")):
        b = pd.cut(bt[col], edges, include_lowest=True)
        g = bt.groupby(b, observed=True).agg(pred=(col, "mean"), obs=("win", "mean"), n=(col, "size"))
        ax.plot(g["pred"], g["obs"], color=c, lw=1.4, zorder=2)
        ax.scatter(g["pred"], g["obs"], s=26 + 90 * g["n"] / g["n"].max(), color=c, marker=m, zorder=3,
                   edgecolor="white", linewidth=1.2, label=lab)
        top = max(top, g["pred"].max(), g["obs"].max())
    top = min(1.0, top * 1.1)
    ax.plot([0, top], [0, top], color=MUTED, lw=1, ls=(0, (4, 3)), zorder=1)
    ax.text(top * 0.62, top * 0.54, "perfectly calibrated", color=MUTED, fontsize=8.5, rotation=34)
    ax.set_xlim(0, top)
    ax.set_ylim(0, top)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_xlabel("Predicted win probability")
    ax.set_ylabel("How often drivers in that bin actually won")
    ax.grid(True)
    ax.legend(frameon=False, loc="upper left", fontsize=8.5)
    heading(ax, "Are the probabilities honest?", "Dot size = number of driver-races in the bin")
    return save(fig, "calibration.png", out_dir)


def importance(imp, year, out_dir, top=15):
    s = imp.head(top)
    fig, ax = plt.subplots(figsize=(8.2, 0.34 * len(s) + 1.5))
    y = np.arange(len(s))
    ax.barh(y, s.values, height=0.62, color=ACCENT)
    ax.set_yticks(y, [NICE.get(k, k.replace("_", " ")) for k in s.index])
    ax.invert_yaxis()
    ax.grid(axis="x")
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Increase in log-loss when the feature is shuffled")
    for yi, v in enumerate(s.values):
        ax.text(v + s.values.max() * 0.01, yi, f"{v:.3f}", va="center", fontsize=8.5, color=INK2)
    ax.set_xlim(0, s.values.max() * 1.15)
    heading(ax, "What the win model relies on", f"Permutation importance on held-out {year}; bigger = more useful")
    return save(fig, "feature_importance.png", out_dir)


# ----------------------------------------------------------------------------
def make_all(df, pred, mode, bt, summary, imp, imp_year, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    hist = df[~df["is_upcoming"]]
    jobs = [
        ("standings_drivers", lambda: standings(hist, out_dir, "driver")),
        ("standings_teams", lambda: standings(hist, out_dir, "team")),
        ("points_progression", lambda: points_progression(hist, out_dir)),
        ("recent_form", lambda: recent_form(hist, out_dir)),
        ("team_strength", lambda: team_strength(df, out_dir)),
    ]
    if pred is not None:
        jobs += [("win_probabilities", lambda: win_probabilities(pred, mode, out_dir)),
                 ("track_history", lambda: track_history(hist, pred, out_dir))]
    if bt is not None and len(bt):
        jobs += [("backtest_accuracy", lambda: backtest_accuracy(summary, out_dir)),
                 ("calibration", lambda: calibration(bt, out_dir))]
    if imp is not None:
        jobs.append(("feature_importance", lambda: importance(imp, imp_year, out_dir)))
    paths = {}
    for name, fn in jobs:
        try:
            paths[name] = fn()
        except Exception as e:                       # one broken chart must not kill the run
            plt.close("all")
            print(f"  ! chart '{name}' failed: {type(e).__name__}: {e}")
    return paths