#!/usr/bin/env python3
"""Build the PITWALL website: inject the race-forecast dial into docs/PITWALL — Formula 1.html.

Reads the model's outputs (output/data.json, output/predictions.csv,
output/backtest_by_race.csv, data/upcoming_race.csv) and writes index.html
in the project root — a single self-contained file, no server needed.

    python3 build_site.py
"""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "docs" / "PITWALL-Formula-1.html"
OUT = ROOT / "index.html"

# PITWALL accent palette (matches the template's .tag colours)
OK = "#27f4d2"      # teal  - model called it
BAD = "#e10600"     # red   - model missed
POD = "#ffd735"     # amber - podium bars


def load_predictions():
    """Upcoming-race forecast rows from predictions.csv (output/ takes priority, falls back to demo)."""
    path = ROOT / "output" / "predictions.csv"
    if not path.exists():
        path = ROOT / "output_demo" / "predictions.csv"
    if not path.exists():
        return None, None, []
    meta, rows = {}, []
    with path.open() as f:
        for r in csv.DictReader(f):
            meta = {"event": r["event_name"], "year": int(r["year"]), "round": int(r["round"]),
                    "location": r["location"]}
            g = r["grid"]
            tc = r.get("team_color", "")
            rows.append({
                "abbr": r["abbr"], "name": r["driver_name"], "team": r["team"],
                "grid": int(float(g)) if g else None,
                "p_win": float(r["p_win"]), "p_podium": float(r["p_podium"]),
                "color": ("#" + tc if tc and not tc.startswith("#") else tc) or "#e10600",
            })
    return meta, None, rows


def load_mode():
    path = ROOT / "output" / "data.json"
    if path.exists():
        try:
            return json.loads(path.read_text()).get("mode", "before qualifying")
        except Exception:
            pass
    return "before qualifying"


def load_event_date():
    path = ROOT / "data" / "upcoming_race.csv"
    if path.exists():
        with path.open() as f:
            for r in csv.DictReader(f):
                return r["event_date"]
    return None


def load_past(n=14):
    """Most recent backtested races, newest first."""
    for subdir in ["output_demo", "output"]:
        path = ROOT / subdir / "backtest_by_race.csv"
        if path.exists():
            break
    else:
        return []
    rows = []
    with path.open() as f:
        for r in csv.DictReader(f):
            rows.append({
                "year": int(r["year"]), "round": int(r["round"]), "event": r["event"],
                "winner": r["winner"],
                "called": r["top1_full"] == "1.0",
                "called_preq": r["top1_preq"] == "1.0",
                "podiums": int(float(r["podium_hits_full"] or 0)),
            })
    return rows[-n:][::-1]


def load_team_colors():
    """team -> hex colour, from the dashboard standings data."""
    colors = {}
    # always check output/data.json which has full driverStandings and teamStandings
    for path in [ROOT / "output" / "data.json", ROOT / "output_demo" / "data.json"]:
        if path.exists():
            try:
                data = json.loads(path.read_text())
                # From driverStandings
                for d in data.get("driverStandings", []):
                    if d.get("team") and d.get("team_color"):
                        colors[d["team"]] = d["team_color"]
                # From teamStandings (covers all teams)
                for t in data.get("teamStandings", []):
                    if t.get("name") and t.get("color"):
                        colors[t["name"]] = t["color"]
            except Exception:
                pass
    return colors


def load_standings(n=5):
    """Driver + team standings from data.json (or race_results.csv as fallback)."""
    path = ROOT / "output" / "data.json"
    drivers, teams = [], []
    if path.exists():
        try:
            d = json.loads(path.read_text())
            drivers = d.get("driverStandings", [])[:n]
            teams = d.get("teamStandings", [])[:n]
            return drivers, teams
        except Exception:
            pass
    # fallback: compute from race_results.csv
    results = ROOT / "data" / "race_results.csv"
    if results.exists():
        try:
            import collections
            latest_year, by_drv, by_team = None, collections.defaultdict(lambda: [0, 0, "", ""]), collections.defaultdict(lambda: [0, 0, ""])
            with results.open() as f:
                for r in csv.DictReader(f):
                    y = int(r["year"])
                    latest_year = max(latest_year or y, y)
            with results.open() as f:
                for r in csv.DictReader(f):
                    if int(r["year"]) != latest_year:
                        continue
                    pts = float(r["points"] or 0) + float(r["sprint_points"] or 0)
                    win = 1 if (r["finish"] or "").split(".")[0] == "1" else 0
                    d = by_drv[r["driver_name"]]
                    d[0] += pts; d[1] += win; d[2] = r["team"]; d[3] = r["team_color"]
                    t = by_team[r["team"]]
                    t[0] += pts; t[1] += win; t[2] = r["team_color"]
            drivers = [{"driver_name": k, "team": v[2], "pts": int(v[0]), "wins": int(v[1]),
                        "team_color": ("#" + v[3] if v[3] and not v[3].startswith("#") else v[3]) or "#e10600"}
                       for k, v in sorted(by_drv.items(), key=lambda x: -x[1][0])][:n]
            teams = [{"name": k, "pts": int(v[0]), "wins": int(v[1]),
                      "color": ("#" + v[2] if v[2] and not v[2].startswith("#") else v[2]) or "#e10600"}
                     for k, v in sorted(by_team.items(), key=lambda x: -x[1][0])][:n]
        except Exception:
            pass
    return drivers, teams


def load_drivers():
    """Featured drivers = current standings order."""
    drivers, _ = load_standings(4)
    return drivers


def load_season_races():
    """All completed races this season (for the calendar rounds strip)."""
    path = ROOT / "data" / "race_results.csv"
    races = []
    if path.exists():
        seen, latest_year = {}, None
        with path.open() as f:
            for r in csv.DictReader(f):
                latest_year = max(latest_year or int(r["year"]), int(r["year"]))
        with path.open() as f:
            for r in csv.DictReader(f):
                if int(r["year"]) != latest_year:
                    continue
                key = (r["year"], r["round"])
                if key not in seen:
                    seen[key] = {"year": int(r["year"]), "round": int(r["round"]),
                                 "event": r["event_name"], "location": r["location"]}
                if r["finish"] and r["finish"].split(".")[0] == "1":
                    seen[key]["winner"] = r["driver_name"]
        races = sorted(seen.values(), key=lambda x: x["round"])
    return races


# ----------------------------------------------------------------------------
CSS = """
/* ---- race forecast dial ---- */
#forecast .fcwrap{display:grid;grid-template-columns:minmax(150px,230px) 1fr;gap:20px;align-items:stretch}
#forecast .fdial{background:var(--panel);clip-path:polygon(0 0,calc(100% - 28px) 0,100% 28px,100% 100%,0 100%);position:relative;padding:24px 20px;display:flex;flex-direction:column;align-items:center;justify-content:space-between;gap:16px}
#forecast .fdial::before{content:"";position:absolute;left:0;top:0;height:5px;width:46%;background:var(--red)}
#forecast .fdial-btn{background:var(--panel2);border:1px solid var(--line);color:var(--text);width:62px;height:56px;font-size:1.25rem;font-weight:900;cursor:pointer;clip-path:polygon(10px 0,100% 0,calc(100% - 10px) 100%,0 100%);transition:background .15s,transform .15s,opacity .15s;font-family:inherit}
#forecast .fdial-btn:hover:not(:disabled){background:var(--red);transform:scale(1.07)}
#forecast .fdial-btn:disabled{opacity:.22;cursor:default}
#forecast .fdial-track{position:relative;flex:1;width:12px;background:var(--line);border-radius:8px;overflow:visible}
#forecast .fdial-knob{position:absolute;left:50%;width:24px;height:24px;transform:translate(-50%,-50%);background:var(--red);border-radius:50%;box-shadow:0 0 16px rgba(225,6,0,.85),0 0 44px rgba(225,6,0,.35);transition:top .4s cubic-bezier(.2,.8,.2,1)}
#forecast .fdial-round{font-weight:900;font-style:italic;color:var(--mute);font-size:.85rem;letter-spacing:.04em}
#forecast .fdial-count{font-weight:900;font-style:italic;font-size:1.5rem;color:var(--text)}
#forecast .fpanel{background:var(--panel);clip-path:polygon(0 0,calc(100% - 36px) 0,100% 36px,100% 100%,0 100%);border-left:6px solid var(--red);padding:26px;min-height:360px;display:flex;flex-direction:column}
#forecast .fpanel-title{margin:0;font-weight:900;font-style:italic;text-transform:uppercase;font-size:clamp(1.4rem,3vw,2.2rem);letter-spacing:-.02em}
#forecast .fpanel-sub{margin:4px 0 18px;color:var(--mute);font-weight:600}
#forecast .frows{display:flex;flex-direction:column;gap:7px;flex:1}
#forecast .frow{display:grid;grid-template-columns:30px 8px 1fr minmax(90px,2fr) 128px;gap:12px;align-items:center;padding:8px 12px;background:rgba(255,255,255,.025);border-left:3px solid var(--line);transition:background .15s}
#forecast .frow:hover{background:rgba(255,255,255,.055)}
#forecast .frow:first-child{border-left-color:var(--red);background:rgba(225,6,0,.07)}
#forecast .frow .pos{font-weight:900;font-style:italic;font-size:1rem;text-align:center;color:var(--mute)}
#forecast .frow:first-child .pos{color:var(--red)}
#forecast .frow .tag{width:6px;height:24px}
#forecast .frow .who{min-width:0}
#forecast .frow .who b{display:block;font-weight:700;font-size:.98rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#forecast .frow .who span{font-size:.74rem;color:var(--mute)}
#forecast .fbars{display:flex;flex-direction:column;gap:4px;min-width:0}
#forecast .fbar{height:9px;background:var(--line);border-radius:2px;overflow:hidden}
#forecast .fbar i{display:block;height:100%;width:0;background:var(--red);transition:width .8s cubic-bezier(.2,.8,.2,1)}
#forecast .fbar.pod i{background:#27f4d2}
#forecast .fvals{font-variant-numeric:tabular-nums;text-align:right;font-weight:700;font-size:.85rem;line-height:1.5}
#forecast .fvals em{font-style:normal;color:var(--mute);font-weight:400;font-size:.74rem;display:block}
#forecast .chip{display:inline-block;padding:5px 14px;font-weight:700;font-size:.8rem;clip-path:polygon(8px 0,100% 0,calc(100% - 8px) 100%,0 100%)}
#forecast .chip.ok{background:rgba(39,244,210,.12);color:#27f4d2;box-shadow:inset 0 0 0 1px rgba(39,244,210,.5)}
#forecast .chip.bad{background:rgba(225,6,0,.14);color:#ff6a60;box-shadow:inset 0 0 0 1px rgba(225,6,0,.55)}
#forecast .chip.dim{background:rgba(255,255,255,.04);color:var(--mute);box-shadow:inset 0 0 0 1px var(--line)}
#forecast .fstats{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}
#forecast .fwinner{display:flex;align-items:baseline;gap:14px;margin:6px 0 4px}
#forecast .fwinner b{font-weight:900;font-style:italic;font-size:clamp(2.2rem,6vw,4.2rem);line-height:1;letter-spacing:-.03em;color:var(--text)}
#forecast .fwinner span{color:var(--mute);font-weight:600}
#forecast .fpast-note{color:var(--mute);font-size:.85rem;font-weight:600;margin-top:auto;padding-top:14px}
@media(max-width:860px){#forecast .fcwrap{grid-template-columns:1fr}#forecast .fdial{flex-direction:row;padding:14px 20px}#forecast .fdial-track{width:auto;height:12px;flex:1}#forecast .fdial-knob{top:50%!important;left:var(--x,50%)}}
"""

# ----------------------------------------------------------------------------
# JS: dial state machine. data injected as FC_DATA (JSON).
# ----------------------------------------------------------------------------
JS = """
(function(){
  var D = __FC_DATA__;
  if(!D || !D.meta) return;
  var $ = function(id){return document.getElementById(id);};
  var face = $('fdFace'), knob = $('fdKnob'), track = $('fdTrack'),
      up = $('fdUp'), down = $('fdDown'), panel = $('fpanel');
  var past = D.past, total = 1 + past.length, i = 0;   // 0 = upcoming, 1.. = steps back

  function pct(v){ return (v*100).toFixed(1) + '%'; }
  function esc(s){ return String(s).replace(/[&<>]/g, function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;'}[c];}); }

  function render(){
    var html = '';
    if(i === 0){
      var m = D.meta, preds = D.predictions.slice(0, 10);
      panel.querySelector('.fpanel-title').textContent = m.event + ' ' + m.year;
      panel.querySelector('.fpanel-sub').textContent = 'Forecast \\u00b7 ' + D.mode +
        (D.predictions[0] && D.predictions[0].grid ? ' \\u00b7 grid set' : '');
      preds.forEach(function(p, n){
        var col = p.color || '#e10600';
        html += '<div class="frow rv in" style="transition-delay:' + (n*60) + 'ms">'
          + '<span class="pos">' + (n+1) + '</span>'
          + '<span class="tag" style="background:' + col + '"></span>'
          + '<span class="who"><b>' + esc(p.name) + '</b><span>' + esc(p.team)
          + (p.grid ? ' \\u00b7 P' + p.grid : '') + '</span></span>'
          + '<span class="fbars"><span class="fbar"><i data-w="' + (p.p_win*100) + '" style="background:' + col + '"></i></span>'
          + '<span class="fbar pod"><i data-w="' + (p.p_podium*100) + '"></i></span></span>'
          + '<span class="fvals">' + pct(p.p_win) + '<em>podium ' + pct(p.p_podium) + '</em></span></div>';
      });
      html += '<p class="fpast-note">Win probabilities sum to 100% over the grid, podium to 300%. '
        + 'Press \\u25b2 to replay how the model did on past races.</p>';
    } else {
      var r = past[i-1];
      panel.querySelector('.fpanel-title').textContent = r.event + ' ' + r.year;
      panel.querySelector('.fpanel-sub').textContent = 'Result \\u00b7 round ' + r.round;
      html += '<div class="fwinner"><b>' + esc(r.winner) + '</b><span>won from the data of '
        + r.year + ', round ' + r.round + '</span></div>'
        + '<div class="fstats">'
        + '<span class="chip ' + (r.called ? 'ok' : 'bad') + '">' + (r.called ? '\\u2713 winner called' : '\\u2717 winner missed') + '</span>'
        + '<span class="chip ' + (r.called_preq ? 'ok' : 'bad') + '">' + (r.called_preq ? '\\u2713 called pre-quali' : '\\u2717 missed pre-quali') + '</span>'
        + '<span class="chip dim">' + r.podiums + '/3 podium called</span></div>'
        + '<p class="fpast-note">Walk-forward backtest: this race was predicted using only earlier data. '
        + 'Press \\u25bc to return to the next race.</p>';
    }
    panel.querySelector('.frows').innerHTML = html;
    // animate bars in
    requestAnimationFrame(function(){
      panel.querySelectorAll('.fbar i').forEach(function(el){
        el.style.width = Math.min(100, parseFloat(el.getAttribute('data-w'))) + '%';
      });
    });
    // knob: track top = oldest, bottom = upcoming
    var t = total > 1 ? i / (total - 1) : 0.5;
    if(track){ knob.style.top = ((1 - t) * 100) + '%'; }
    if(up) up.disabled = i >= total - 1;
    if(down) down.disabled = i <= 0;
    face && (face.querySelector('.fdial-count').textContent = i === 0 ? 'NEXT' : '\\u2212' + i);
  }

  up && up.addEventListener('click', function(){ if(i < total - 1){ i++; render(); } });
  down && down.addEventListener('click', function(){ if(i > 0){ i--; render(); } });
  document.addEventListener('keydown', function(e){
    if(e.key === 'ArrowUp'){ e.preventDefault(); up && !up.disabled && up.click(); }
    if(e.key === 'ArrowDown'){ e.preventDefault(); down && !down.disabled && down.click(); }
  });

  // countdown to the race
  var cd = document.querySelector('#races .next .cd');
  if(cd && D.date){
    var target = new Date(D.date + 'T15:00:00');
    function tick(){
      var d = target - new Date();
      if(d < 0) d = 0;
      var days = Math.floor(d/864e5), hrs = Math.floor(d%864e5/36e5),
          min = Math.floor(d%36e5/6e4), sec = Math.floor(d%6e4/1e3);
      var b = cd.querySelectorAll('b');
      if(b.length >= 4){
        b[0].textContent = days; b[1].textContent = hrs;
        b[2].textContent = min;  b[3].textContent = sec;
      }
    }
    tick(); setInterval(tick, 1000);
    var np = document.querySelector('#races .next p');
    if(np) np.textContent = 'Next race \\u00b7 ' + D.meta.event;
  }
  render();
})();

/* ---- fill calendar rounds, drivers, teams, standings ---- */
(function(){
  var D = __FC_DATA__;
  if(!D) return;
  var $ = function(s, r){ return (r || document).querySelector(s); };
  var $$ = function(s, r){ return [].slice.call((r || document).querySelectorAll(s)); };
  function esc(s){ return String(s).replace(/[&<>]/g, function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;'}[c];}); }

  /* calendar rounds strip: one tile per completed race + the upcoming one */
  var rounds = $('.rounds');
  if(rounds && D.season && D.season.length){
    var max = D.season.length + 1;
    rounds.innerHTML = D.season.map(function(r){
      var done = r.winner ? ' done' : '';
      return '<div class="rd it' + done + '" title="' + esc(r.event) + (r.winner ? ' \\u00b7 won by ' + esc(r.winner) : '') + '">'
        + '<i>' + r.round + '</i><span class="bar"></span><span class="bar s"></span></div>';
    }).join('') + '<div class="rd it next-rd" title="' + esc(D.meta.event) + '"><i>' + D.meta.round + '</i><span class="bar"></span><span class="bar s"></span></div>';
    var cap = $('#races .head a');
    if(cap) cap.textContent = D.season.length + ' races done \\u00b7 ' + D.meta.year;
  }

  /* drivers grid: 4 cards from the forecast (the model's picks) */
  var grid = $('#drivers .grid');
  if(grid && D.predictions.length){
    grid.innerHTML = D.predictions.slice(0, 4).map(function(p){
      var col = p.color || '#e10600';
      return '<div class="card dv it" style="--t:' + col + '">'
        + '<b class="no">' + (p.grid ? 'P' + p.grid : '\\u2013') + '</b>'
        + '<h3>' + esc(p.name) + '</h3>'
        + '<div class="bar"><i style="display:block;height:100%;width:' + (p.p_win*100).toFixed(1) + '%;background:' + col + '"></i></div>'
        + '<div class="bar s"><i style="display:block;height:100%;width:' + (p.p_podium*100).toFixed(1) + '%;background:' + col + ';opacity:.55"></i></div>'
        + '<span style="position:relative;font-size:.72rem;color:var(--mute);margin-top:8px;letter-spacing:.04em">' + esc(p.team) + ' \\u00b7 win ' + (p.p_win*100).toFixed(1) + '%</span></div>';
    }).join('');
  }

  /* teams strip */
  var teams = $('#teams .teams');
  if(teams && D.teams && D.teams.length){
    var maxPts = Math.max.apply(null, D.teams.map(function(t){ return t.pts || 1; }));
    teams.innerHTML = D.teams.map(function(t){
      var w = Math.max(8, Math.round((t.pts / maxPts) * 100));
      return '<div class="tm it" style="--c:' + t.color + '"><span class="sw"></span>'
        + '<b style="font-weight:700;font-size:.95rem">' + esc(t.name) + '</b>'
        + '<div class="bar" style="width:' + w + '%"></div>'
        + '<span style="font-size:.75rem;color:var(--mute)">' + (t.pts || 0) + ' pts \\u00b7 ' + (t.wins || 0) + ' wins</span></div>';
    }).join('');
  }

  /* standings tower + constructors bars */
  var tower = $('#standings .tower');
  if(tower && D.drivers && D.drivers.length){
    var maxD = Math.max.apply(null, D.drivers.map(function(d){ return d.pts || 1; }));
    tower.innerHTML = D.drivers.map(function(d, i){
      var w = Math.max(6, Math.round((d.pts / maxD) * 100));
      return '<div class="row it"><span class="pos">' + (i+1) + '</span>'
        + '<span class="tag" style="background:' + (d.team_color || '#e10600') + '"></span>'
        + '<div style="min-width:0"><b style="font-weight:700;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">' + esc(d.driver_name) + '</b>'
        + '<span style="font-size:.72rem;color:var(--mute)">' + esc(d.team) + '</span></div>'
        + '<div class="bar" style="width:' + w + '%"></div></div>';
    }).join('');
  }
  var cons = $('#standings .cons');
  if(cons && D.teams && D.teams.length){
    var maxT = Math.max.apply(null, D.teams.map(function(t){ return t.pts || 1; }));
    cons.innerHTML = D.teams.slice(0, 6).map(function(t){
      var w = Math.max(6, Math.round((t.pts / maxT) * 100));
      return '<i style="--w:' + w + '%;--c:' + t.color + '" title="' + esc(t.name) + ' \\u00b7 ' + t.pts + ' pts"></i>';
    }).join('');
  }
  var stCap = $('#standings .head a');
  if(stCap) stCap.textContent = D.meta.year + ' season';
})();
"""


def build():
    template = TEMPLATE.read_text(encoding="utf-8")

    meta, _, preds = load_predictions()
    if not meta or not preds:
        raise SystemExit("No predictions found. Run `python3 run.py --demo --no-backtest` first.")

    team_colors = load_team_colors()
    for p in preds:
        p["color"] = team_colors.get(p["team"])

    drivers, teams = load_standings()
    fc_data = {
        "meta": meta,
        "mode": load_mode(),
        "date": load_event_date(),
        "predictions": preds,
        "past": load_past(),
        "drivers": drivers,
        "teams": teams,
        "season": load_season_races(),
    }
    js = JS.replace("__FC_DATA__", json.dumps(fc_data, ensure_ascii=False).replace("</", "<\\/"))

    # 1. inject CSS before the closing </style>
    template = template.replace("</style>", CSS + "\n</style>", 1)

    # 2. nav link - add Forecast link
    template = template.replace(
        '<div class="links"><a class="on" href="#top">Home</a><a href="#races">Races</a><a href="#drivers">Drivers</a><a href="#teams">Teams</a><a href="#standings">Standings</a></div>',
        '<div class="links"><a class="on" href="#top">Home</a><a href="#races">Races</a><a href="#drivers">Drivers</a><a href="#teams">Teams</a><a href="#standings">Standings</a><a href="#forecast">Forecast</a></div>', 1)

    # 3. forecast section right before the drivers section
    section = """<section id="forecast">
  <div class="head"><h2>Race forecast</h2><a href="#forecast">model dial</a></div>
  <div class="fcwrap">
    <div class="fdial">
      <button class="fdial-btn" id="fdUp" aria-label="Previous race">&#9650;</button>
      <div class="fdial-track" id="fdTrack"><div class="fdial-knob" id="fdKnob"></div></div>
      <button class="fdial-btn" id="fdDown" aria-label="Next race">&#9660;</button>
      <span class="fdial-round" id="fdFace"><span class="fdial-count">NEXT</span></span>
    </div>
    <div class="fpanel" id="fpanel">
      <h3 class="fpanel-title">&nbsp;</h3>
      <p class="fpanel-sub">&nbsp;</p>
      <div class="frows"></div>
    </div>
  </div>
</section>
"""
    template = template.replace('<section id="drivers">', section + '<section id="drivers">', 1)

    # 4. inject the script before </body>
    template = template.replace("</body>", "<script>" + js + "</script>\n</body>", 1)

    OUT.write_text(template, encoding="utf-8")
    n_past = len(fc_data["past"])
    print(f"Built {OUT.name}: {meta['event']} {meta['year']} ({fc_data['mode']}), "
          f"{len(preds)} forecast rows, {n_past} past races on the dial")


if __name__ == "__main__":
    build()
