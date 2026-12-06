"""Single-file HTML dashboard (charts embedded, opens offline).
Also generates a modern UIkit-based web dashboard in dashboard/."""
import base64
import datetime as dt
import html
import json
from pathlib import Path

import pandas as pd

import config as C
from plots import hexc, surname

# --- Legacy HTML report (for backward compatibility) ---
CSS = """
:root{--ink:#1f2430;--ink2:#5b6270;--line:#e8eaee;--bg:#f6f7f9;--card:#fff;--accent:#2f5fd0}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1120px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:38px 0 12px}
.sub{color:var(--ink2);margin:0 0 18px}
.banner{background:#fff4e5;border:1px solid #ffd8a8;color:#7a4a00;padding:10px 14px;border-radius:10px;margin:14px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:0 0 16px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:820px){.grid2{grid-template-columns:1fr}}
img{max-width:100%;height:auto;display:block}
table{border-collapse:collapse;width:100%;font-size:14px}
th{font-weight:600;text-align:left;color:var(--ink2);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
th,td{padding:7px 8px;border-bottom:1px solid var(--line)}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px;vertical-align:middle}
.bar{display:inline-block;height:9px;border-radius:5px;vertical-align:middle;margin-right:8px}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:0 0 16px}
@media(max-width:820px){.tiles{grid-template-columns:1fr 1fr}}
.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.tile b{display:block;font-size:24px}.tile span{color:var(--ink2);font-size:12.5px}
.note{color:var(--ink2);font-size:13px}
"""


def _img(path, alt):
    b64 = base64.b64encode(path.read_bytes()).decode()
    return f'<img alt="{html.escape(alt)}" src="data:image/png;base64,{b64}>'


def _card(images, key, alt):
    return f'<div class="card">{_img(images[key], alt)}</div>' if key in images else ""


def _pred_table(pred, top=12):
    mx = pred["p_win"].max()
    rows = []
    for _, r in pred.head(top).iterrows():
        col = hexc(r["team_color"])
        grid = f"P{int(r['grid'])}" if pd.notna(r["grid"]) else "–"
        here = (f"P{r['trk_drv_avg_finish']:.1f} ({int(r['trk_drv_starts'])})"
                if r["trk_drv_starts"] > 0 and pd.notna(r["trk_drv_avg_finish"]) else "–")
        form = f"P{r['drv_form5']:.1f}" if pd.notna(r["drv_form5"]) else "–"
        rows.append(
            f"<tr><td><span class='dot' style='background:{col}'></span>{html.escape(str(r['driver_name']))}</td>"
            f"<td>{html.escape(str(r['team']))}</td><td class='num'>{grid}</td>"
            f"<td class='num'><span class='bar' style='width:{max(2, 90 * r['p_win'] / mx):.0f}px;background:{col}'></span>"
            f"<b>{r['p_win']:.1%}</b></td><td class='num'>{r['p_podium']:.0%}</td>"
            f"<td class='num'>{form}</td><td class='num'>{int(r['drv_season_pts'])}</td><td class='num'>{here}</td></tr>")
    head = ("<tr><th>Driver</th><th>Team</th><th class='num'>Grid</th><th class='num'>Win</th>"
            "<th class='num'>Podium</th><th class='num'>Form (last 5)</th><th class='num'>Season pts</th>"
            "<th class='num'>Avg finish here (starts)</th></tr>")
    return f"<table>{head}{''.join(rows)}</table>"


def build(out_dir, images, pred, mode, summary, meta):
    parts = []
    if meta.get("synthetic"):
        parts.append("<div class='banner'><b>Demo data.</b> Every driver, team and result on this page is generated "
                     "for testing. Run without <code>--demo</code> to use real FastF1 data.</div>")
    ev = f"{pred['event_name'].iloc[0]} {int(pred['year'].iloc[0])}" if pred is not None else "no upcoming race found"
    parts.append(f"<h1>F1 race forecast</h1><p class='sub'>{html.escape(ev)} · forecast {mode or ''} · "
                 f"built {dt.datetime.now():%d %b %Y %H:%M} · {meta['n_races']} races of history "
                 f"({meta['first_year']}–{meta['last_year']})</p>")

    if pred is not None:
        parts.append("<h2>Next race</h2>")
        if mode == "before qualifying":
            parts.append("<div class='banner'>Qualifying hasn't happened yet, so this is a <b>pre-qualifying</b> "
                         "forecast built from form, car strength and track history. Re-run after qualifying "
                         "and the model also uses the grid and qualifying pace.</div>")
        parts.append(f"<div class='card'>{_pred_table(pred)}</div>")
        parts.append(f"<div class='card'>{_img(images['win_probabilities'], 'Win and podium probabilities')}</div>"
                     if "win_probabilities" in images else "")
        parts.append(_card(images, "track_history", "Track history"))

    parts.append("<h2>Championship</h2><div class='grid2'>" + _card(images, "standings_drivers", "Drivers standings")
                 + _card(images, "standings_teams", "Constructors standings") + "</div>")
    parts.append(_card(images, "points_progression", "Points progression"))

    parts.append("<h2>Form and car strength</h2>" + _card(images, "recent_form", "Recent form")
                 + _card(images, "team_strength", "Team strength"))

    if summary is not None and len(summary):
        a = summary.loc["all"]
        parts.append("<h2>How good is the model?</h2>")
        parts.append(
            "<div class='tiles'>"
            f"<div class='tile'><b>{a['top1_full']:.0%}</b><span>winner called right after qualifying "
            f"(pole sitter alone: {a['top1_pole']:.0%})</span></div>"
            f"<div class='tile'><b>{a['top1_preq']:.0%}</b><span>winner called right before qualifying</span></div>"
            f"<div class='tile'><b>{a['top3_full']:.0%}</b><span>winner inside the model's top 3 (after qualifying)</span></div>"
            f"<div class='tile'><b>{a['logloss_full']:.2f}</b><span>log-loss, lower is better "
            f"(guessing: {a['logloss_uniform']:.2f})</span></div></div>")
        parts.append(_card(images, "backtest_accuracy", "Backtest accuracy"))
        parts.append("<div class='grid2'>" + _card(images, "calibration", "Calibration")
                     + _card(images, "feature_importance", "Feature importance") + "</div>")
        parts.append("<p class='note'>Backtest = walk-forward over past races, each predicted using only earlier "
                     "data. Race winners are inherently noisy: a good model beats the simple baselines and has "
                     "honest probabilities (calibration chart), but will still miss many races.</p>")
    parts.append("<p class='note'>Probabilities are statistical estimates, not betting advice.</p>")
    page = (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width,initial-scale=1'><title>F1 race forecast</title><style>{CSS}</style></head>"
            f"<body><div class='wrap'>{''.join(parts)}</div></body></html>")
    path = out_dir / "report.html"
    path.write_text(page, encoding="utf-8")
    return path


# --- Modern Dashboard (UIkit-based) ---
DASHBOARD_HTML = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>F1 Race Predictor | Dashboard</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/uikit@3.16.21/dist/css/uikit.min.css">
    <link rel="stylesheet" href="styles.css">
</head>
<body class="f1-dark">
    <div id="app">
        <!-- Loading Screen with Headlight Animation -->
        <div v-if="loading" class="loading-screen">
            <div class="headlights">
                <div class="headlight left"></div>
                <div class="headlight right"></div>
            </div>
            <div class="f1-logo">
                <span class="f1-red">F1</span><span class="f1-gold">Predictor</span>
            </div>
            <div class="spinner"></div>
            <p>Loading championship data...</p>
        </div>

        <div v-else>
            <!-- Demo Banner -->
            <div v-if="isDemo" class="demo-banner">
                <span>⚠️</span>
                <span><b>Demo data.</b> Every driver, team and result on this page is generated for testing.
                Run without <code>--demo</code> to use real FastF1 data.</span>
            </div>

            <div class="dashboard">
                <!-- Header -->
                <header class="dashboard-header">
                    <div class="header-content">
                        <div class="f1-logo">
                            <span class="f1-red">F1</span><span class="f1-gold">Predictor</span>
                        </div>
                        <div class="header-info">
                            <h1 class="event-title">{{ currentEvent }}</h1>
                            <p class="event-meta">{{ modeText }} · updated {{ lastUpdated }}</p>
                            <div class="mode-indicator">
                                <span v-if="mode === 'before_qualifying'" class="badge before">Pre-Qualifying Forecast</span>
                                <span v-else class="badge after">Post-Qualifying Forecast</span>
                            </div>
                        </div>
                        <button class="uk-button refresh-btn" @click="refreshData">↻ Refresh</button>
                    </div>
                </header>

                <!-- Next Race Section -->
                <section v-if="predictions.length > 0">
                    <h2 class="section-title">🏁 Next race — win &amp; podium probabilities</h2>

                    <div class="uk-grid uk-grid-match uk-child-width-1-2@m" uk-grid>
                        <div>
                            <div class="uk-card">
                                <div class="uk-card-header">
                                    <h3 class="uk-card-title">Win probability</h3>
                                </div>
                                <div class="uk-card-body">
                                    <div class="probabilities-list">
                                        <div v-for="(pred, i) in predictions" :key="'w' + i" class="probability-item">
                                            <div class="probability-rank">{{ i + 1 }}</div>
                                            <div class="probability-driver">
                                                <span class="driver-name">{{ pred.driver_name }}</span>
                                                <span class="team-name">{{ pred.team }}<template v-if="pred.grid !== null"> · P{{ pred.grid }}</template></span>
                                            </div>
                                            <div class="probability-bar">
                                                <div class="bar-fill" :style="'width:' + (pred.p_win * 100) + '%; background:' + (pred.team_color || '#e10600')"></div>
                                            </div>
                                            <div class="probability-value">{{ (pred.p_win * 100).toFixed(1) }}%</div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>

                        <div>
                            <div class="uk-card">
                                <div class="uk-card-header">
                                    <h3 class="uk-card-title">Podium probability</h3>
                                </div>
                                <div class="uk-card-body">
                                    <div class="probabilities-list">
                                        <div v-for="(pred, i) in predictions" :key="'p' + i" class="probability-item">
                                            <div class="probability-rank">{{ i + 1 }}</div>
                                            <div class="probability-driver">
                                                <span class="driver-name">{{ pred.driver_name }}</span>
                                                <span class="team-name">{{ pred.team }}<template v-if="pred.grid !== null"> · P{{ pred.grid }}</template></span>
                                            </div>
                                            <div class="probability-bar">
                                                <div class="bar-fill podium" :style="'width:' + (pred.p_podium * 100) + '%; background:' + (pred.team_color || '#e10600')"></div>
                                            </div>
                                            <div class="probability-value">{{ (pred.p_podium * 100).toFixed(1) }}%</div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>

                    <p class="event-meta" style="margin-top: 0.8rem">
                        Win probabilities sum to 100% over the grid, podium probabilities to 300%.
                        P = grid slot. Model uses form, car strength and track history.
                    </p>
                </section>

                <!-- Charts Section -->
                <section v-if="images && Object.keys(images).length > 0">
                    <h2 class="section-title">📊 Race Analysis</h2>

                    <div v-if="images.win_probabilities" class="uk-margin">
                        <div class="uk-card">
                            <div class="uk-card-body">
                                <img :src="images.win_probabilities" alt="Win and podium probabilities" class="chart-image">
                            </div>
                        </div>
                    </div>

                    <div v-if="images.track_history" class="uk-margin">
                        <div class="uk-card">
                            <div class="uk-card-body">
                                <img :src="images.track_history" alt="Track history" class="chart-image">
                            </div>
                        </div>
                    </div>
                </section>

                <section>
                    <h2 class="section-title">🏆 Championship standings</h2>

                    <div class="uk-grid uk-grid-match uk-child-width-1-2@m" uk-grid>
                        <div>
                            <div class="uk-card">
                                <div class="uk-card-header">
                                    <h3 class="uk-card-title">Drivers' championship</h3>
                                </div>
                                <div class="uk-card-body">
                                    <table class="uk-table uk-table-striped uk-table-middle uk-table-small">
                                        <thead>
                                            <tr>
                                                <th class="uk-table-shrink">#
                                                </th>
                                                <th>Driver</th>
                                                <th class="uk-text-right">Wins</th>
                                                <th class="uk-text-right">Pts</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <tr v-for="(driver, i) in driverStandings" :key="i">
                                                <td><span class="position-badge" :class="positionClass(i + 1)">{{ i + 1 }}</span></td>
                                                <td>
                                                    <span class="driver-cell">
                                                        <span class="driver-name-small" :style="'color:' + (driver.team_color || '#ffd735')">{{ driver.driver_name }}</span>
                                                        <span class="team-acronym">{{ acronym(driver.team) }}</span>
                                                    </span>
                                                </td>
                                                <td class="uk-text-right num">{{ driver.wins }}</td>
                                                <td class="uk-text-right num"><b>{{ driver.pts }}</b></td>
                                            </tr>
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        </div>

                        <div>
                            <div class="uk-card">
                                <div class="uk-card-header">
                                    <h3 class="uk-card-title">Constructors' championship</h3>
                                </div>
                                <div class="uk-card-body">
                                    <table class="uk-table uk-table-striped uk-table-middle uk-table-small">
                                        <thead>
                                            <tr>
                                                <th class="uk-table-shrink">#
                                                </th>
                                                <th>Team</th>
                                                <th class="uk-text-right">Wins</th>
                                                <th class="uk-text-right">Pts</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            <tr v-for="(team, i) in teamStandings" :key="i">
                                                <td><span class="position-badge" :class="positionClass(i + 1)">{{ i + 1 }}</span></td>
                                                <td>
                                                    <span class="driver-cell">
                                                        <span class="pos-swatch" :style="'background:' + (team.color || '#e10600')"></span>
                                                        <span class="team-cell">{{ team.name }}</span>
                                                    </span>
                                                </td>
                                                <td class="uk-text-right num">{{ team.wins }}</td>
                                                <td class="uk-text-right num"><b>{{ team.pts }}</b></td>
                                            </tr>
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>

                <!-- Charts 2 Section -->
                <section v-if="images && (images.points_progression || images.recent_form || images.team_strength)">
                    <h2 class="section-title">📈 Season Progress</h2>

                    <div class="uk-grid uk-grid-match uk-child-width-1-2@m" uk-grid>
                        <div v-if="images.points_progression">
                            <div class="uk-card">
                                <div class="uk-card-body">
                                    <img :src="images.points_progression" alt="Points progression" class="chart-image">
                                </div>
                            </div>
                        </div>
                        <div v-if="images.recent_form">
                            <div class="uk-card">
                                <div class="uk-card-body">
                                    <img :src="images.recent_form" alt="Recent form" class="chart-image">
                                </div>
                            </div>
                        </div>
                    </div>

                    <div v-if="images.team_strength" class="uk-margin uk-margin-top">
                        <div class="uk-card">
                            <div class="uk-card-body">
                                <img :src="images.team_strength" alt="Team strength" class="chart-image">
                            </div>
                        </div>
                    </div>
                </section>

                <!-- Model Performance Section -->
                <section v-if="backtestSummary">
                    <h2 class="section-title">📊 Model performance</h2>

                    <div class="uk-grid uk-grid-match uk-child-width-1-4@m uk-child-width-1-2@s" uk-grid>
                        <div><div class="metric-tile"><div class="metric-value">{{ pct(backtestSummary.top1_full) }}</div><div class="metric-label">Winner called right after qualifying</div></div></div>
                        <div><div class="metric-tile"><div class="metric-value">{{ pct(backtestSummary.top1_preq) }}</div><div class="metric-label">Winner before qualifying</div></div></div>
                        <div><div class="metric-tile"><div class="metric-value f1-red-text">{{ pct(backtestSummary.top1_pole) }}</div><div class="metric-label">Pole sitter wins (baseline)</div></div></div>
                        <div><div class="metric-tile"><div class="metric-value">{{ num(backtestSummary.logloss_full) }}</div><div class="metric-label">Log-loss (lower is better)<template v-if="backtestSummary.logloss_uniform">(guessing: {{ num(backtestSummary.logloss_uniform) }})</template></div></div></div></div>
                    </div>
                </section>

                <!-- Backtest Charts -->
                <section v-if="backtestSummary && images.backtest_accuracy">
                    <h2 class="section-title">🎯 Backtest Results</h2>

                    <div v-if="images.backtest_accuracy" class="uk-margin">
                        <div class="uk-card">
                            <div class="uk-card-body">
                                <img :src="images.backtest_accuracy" alt="Backtest accuracy" class="chart-image">
                            </div>
                        </div>
                    </div>

                    <div class="uk-grid uk-grid-match uk-child-width-1-2@m" uk-grid>
                        <div v-if="images.calibration">
                            <div class="uk-card">
                                <div class="uk-card-body">
                                    <img :src="images.calibration" alt="Calibration" class="chart-image">
                                </div>
                            </div>
                        </div>
                        <div v-if="images.feature_importance">
                            <div class="uk-card">
                                <div class="uk-card-body">
                                    <img :src="images.feature_importance" alt="Feature importance" class="chart-image">
                                </div>
                            </div>
                        </div>
                    </div>
                </section>

                <footer class="dashboard-footer">
                    <p>Probabilities are statistical estimates, not betting advice.<br>
                    Built by the F1 Predictor model · <span class="f1-gold">{{ generatedAt }}</span></p>
                </footer>
            </div>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/vue@3/dist/vue.global.prod.js"></script>
    <script src="dashboard.js"></script>
</body>
</html>'''


def build_dashboard(out_dir: Path, pred, mode, summary, meta) -> Path:
    """Build a modern UIkit-based web dashboard in dashboard/."""
    dashboard_dir = Path(__file__).resolve().parent / "dashboard"
    dashboard_dir.mkdir(parents=True, exist_ok=True)
    (dashboard_dir / "data").mkdir(parents=True, exist_ok=True)

    # Build data object from in-memory values
    predictions = []
    if pred is not None:
        for _, row in pred.head(15).iterrows():
            grid_val = row.get('grid')
            team_color = row.get('team_color', '') if pd.notna(row.get('team_color')) else ''
            predictions.append({
                'driver_name': str(row.get('driver_name', '')),
                'team': str(row.get('team', '')),
                'grid': int(grid_val) if pd.notna(grid_val) else None,
                'p_win': float(row.get('p_win', 0)),
                'p_podium': float(row.get('p_podium', 0)),
                'team_color': hexc(team_color) if team_color else '#C72037'
            })

    # Standings
    driver_standings = []
    team_standings = []
    try:
        season_table = meta.get('season_table')
        if season_table is not None and len(season_table):
            for i, (drv, row) in enumerate(season_table.head(12).iterrows()):
                team = str(row.get('team', ''))
                driver_standings.append({
                    'driver_name': str(drv),
                    'team': team,
                    'pts': int(row.get('pts', 0) or 0),
                    'wins': int(row.get('wins', 0) or 0),
                    'team_color': hexc(row.get('team_color', '')),
                })
            teams = season_table.reset_index().groupby('team').agg({
                'pts': 'sum', 'wins': 'sum', 'team_color': 'last'
            }).sort_values('pts', ascending=False)
            for team_name, row in teams.iterrows():
                team_standings.append({
                    'name': str(team_name),
                    'pts': int(row['pts']),
                    'wins': int(row['wins'] or 0),
                    'color': hexc(row['team_color']),
                })
    except Exception:
        pass

    backtest_summary = None
    if summary is not None and len(summary):
        try:
            all_row = summary.loc['all']
            backtest_summary = {
                'top1_full': float(all_row['top1_full']),
                'top1_preq': float(all_row['top1_preq']),
                'top1_pole': float(all_row['top1_pole']),
                'logloss_full': float(all_row['logloss_full']),
                'logloss_uniform': float(all_row.get('logloss_uniform', 0)),
            }
        except Exception:
            pass

    event_info = {'name': pred['event_name'].iloc[0] if pred is not None else 'Latest',
                  'year': int(pred['year'].iloc[0]) if pred is not None else 2026}

    data = {
        'event': event_info,
        'mode': (mode or 'before_qualifying').replace(' ', '_'),
        'isDemo': bool(meta.get('synthetic', False)),
        'predictions': predictions,
        'driverStandings': driver_standings,
        'teamStandings': team_standings,
        'teamColors': {},
        'backtestSummary': backtest_summary,
        'generatedAt': dt.datetime.now().isoformat()
    }

    # Write JSON
    (dashboard_dir / "data" / "dashboard_data.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')

    # Copy styles.css (skip if already there)
    styles_src = Path(__file__).resolve().parent / "dashboard" / "styles.css"
    styles_dst = dashboard_dir / "styles.css"
    if styles_src.exists() and styles_src != styles_dst:
        import shutil
        shutil.copy(styles_src, styles_dst)

    # Copy chart images from output directory to dashboard directory
    image_names = [
        'win_probabilities', 'track_history', 'points_progression',
        'recent_form', 'team_strength', 'backtest_accuracy',
        'calibration', 'feature_importance', 'standings_drivers', 'standings_teams'
    ]
    images_dir = dashboard_dir / "images"
    images_dir.mkdir(exist_ok=True)

    for img_name in image_names:
        src_img = out_dir / f"{img_name}.png"
        dst_img = images_dir / f"{img_name}.png"
        if src_img.exists() and not dst_img.exists():
            import shutil
            shutil.copy(src_img, dst_img)
            print(f"  Copied: {img_name}.png")

    # Write HTML
    (dashboard_dir / "index.html").write_text(DASHBOARD_HTML, encoding='utf-8')

    print(f"  Dashboard: {dashboard_dir / 'index.html'}")
    return dashboard_dir / "index.html"