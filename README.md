# F1 Race Predictor

[![CI](https://github.com/LeoPanthera/F1_Predictor/workflows/CI/badge.svg)](https://github.com/LeoPanthera/F1_Predictor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastF1](https://img.shields.io/badge/FastF1-3.4+-orange.svg)](https://github.com/theOehrly/Fast-F1)

A statistical model that predicts win and podium probabilities for Formula 1 Grand Prix events using historical race data.

![Dashboard Preview](output/win_probabilities.png)

## Overview

This project builds a walk-forward backtested model that predicts Formula 1 race outcomes:

- **Before Qualifying**: Uses driver form, car strength, track history, championship state
- **After Qualifying**: Adds grid position and qualifying pace
- **Probabilities**: Win probability (sums to 100%), Podium probability (sums to 300%)
- **Validation**: Walk-forward backtesting over past seasons with honest probabilities

## Quick Start

```bash
# Clone and install
git clone https://github.com/LeoPanthera/F1_Predictor.git
cd F1_Predictor
pip install -r requirements.txt

# Run demo (no network required, ~5 seconds)
python run.py --demo --no-backtest

# Run on real data (downloads from FastF1, ~2-3 minutes)
python run.py --no-backtest

# Full run with backtest
python run.py
```

## Command Line Options

| Flag | Description |
|------|-------------|
| `--with-pace` | Adds race-pace features from lap data (slow first time) |
| `--no-backtest` | Skips walk-forward backtest (much faster) |
| `--backtest-from 2022` | First season to backtest (default: last 3 seasons) |
| `--retrain-every 1` | Refit before every backtested race (default: 3) |
| `--start 2020` | First season used for training (default: 2018) |
| `--half-life 30` | How fast old races fade from training, in races (default: 45) |
| `--offline` | Use cached CSVs only, no network |
| `--demo` | Run on generated demo data (invented teams/drivers) |
| `--refresh` | Re-download everything |

## Project Structure

```
F1_Predictor/
├── .github/workflows/ci.yml    # CI pipeline
├── config.py                   # Configuration & constants
├── data.py                     # Data loading (FastF1 → tidy CSVs)
├── features.py                 # Feature engineering (leak-free)
├── model.py                    # Model training & prediction
├── plots.py                    # Chart generation (matplotlib)
├── report.py                   # HTML reports + modern dashboard
├── run.py                      # Main entry point
├── synth.py                    # Synthetic data generation
├── build_site.py               # PITWALL static site builder
├── requirements.txt            # Python dependencies
├── .gitignore                  # Git ignore patterns
├── LICENSE                     # MIT License
├── data/                       # Input data (cached)
│   ├── race_results.csv        # Race results (one row per driver per race)
│   ├── skipped.csv             # Races without FastF1 data
│   ├── upcoming_race.csv       # Next race lineup/qualifying
│   └── fastf1_cache/           # FastF1 session cache
├── dashboard/                  # Interactive web dashboard
│   ├── index.html              # Dashboard UI (Vue 3 + UIkit)
│   ├── dashboard.js            # Frontend logic
│   ├── styles.css              # F1 red/black/gold theme
│   ├── generate.py             # Dashboard data generator
│   └── data/                   # Dashboard JSON data
├── docs/                       # Documentation & PITWALL template
│   ├── README.md               # This file
│   └── PITWALL-Formula-1.html  # PITWALL site template
└── output/                     # Generated outputs (git-ignored)
    ├── report.html             # Legacy HTML report
    ├── predictions.csv         # Win/podium probabilities
    ├── backtest_*.csv          # Backtesting results
    ├── data.json               # Dashboard data
    └── *.png                   # Generated charts
```

## How the Model Works

### Before Qualifying
The model uses:
- **Driver form**: Recent finishes, podium rate, DNF rate, qualifying form
- **Car strength**: Team results, qualifying gaps, Elo ratings
- **Track history**: Past driver/team performance at this circuit
- **Championship state**: Points, wins, gaps to leader

### After Qualifying
Adds:
- **Grid position** and qualifying pace gaps
- **Pole-specific** track conversion rates
- **Front row** advantage

### Model Architecture
- **Targets**: Win (binary) + Podium (top-3 binary)
- **Estimators**: Blend of `HistGradientBoostingClassifier` + regularised `LogisticRegression`
- **Recency weighting**: Exponential decay (half-life = 45 races by default)
- **Probability normalisation**: Winners sum to 100%, podium to 300%

### Validation
Walk-forward backtesting:
- Each race predicted using **only earlier races**
- Models refit every N races (default: 3)
- Metrics: top-1 accuracy, top-3 accuracy, log-loss, Brier score, calibration

## What Gets Generated

### Charts (`output/`)
| Chart | Description |
|-------|-------------|
| `win_probabilities.png` | Win & podium chances per driver |
| `track_history.png` | Past performance at this circuit |
| `standings_drivers.png` | Drivers' championship table |
| `standings_teams.png` | Constructors' championship table |
| `points_progression.png` | Season points timeline |
| `recent_form.png` | Driver performance trends |
| `team_strength.png` | Constructor Elo ratings + pace |
| `backtest_accuracy.png` | Model vs baselines over time |
| `calibration.png` | Prediction reliability |
| `feature_importance.png` | What drives predictions |

### Data (`output/`)
- `predictions.csv` — Current race probabilities
- `backtest_by_race.csv` — Race-by-race backtest results
- `backtest_summary.csv` — Overall model performance
- `data.json` — Dashboard data (standings, predictions, backtest)

## Dashboard

The interactive dashboard is auto-generated when you run the predictor.

### Viewing the Dashboard

**Main Report (offline):**
```bash
open output/report.html
```

**Interactive Dashboard (modern UI):**
```bash
# Option 1: Serve dashboard directory
python -m http.server 8000 --directory dashboard
# Option 2: Serve whole project
python -m http.server 8000
```
Then open `http://localhost:8000` in your browser.

### Features
- 🏁 **Immersive intro** with F1-style lights-out animation
- 📊 **Win & podium probabilities** with team-coloured bars
- 🏆 **Championship standings** (Drivers & Constructors)
- 📈 **Season progress charts** (points progression, recent form, team strength)
- 🎯 **Model performance** (backtest accuracy, calibration, feature importance)
- 🌙 **Dark F1 theme** (red/black/gold) with carbon fibre texture
- 📱 **Responsive** — works on mobile and desktop

### Regenerating Dashboard Data
```bash
python run.py  # Auto-generates dashboard data and copies charts
# Or manually:
python dashboard/generate.py
```

## PITWALL Static Site

A single-file static site with an interactive forecast dial:

```bash
python build_site.py
# Creates index.html in project root
```

Features:
- **Forecast dial**: Navigate upcoming race and past backtested races
- **Season calendar** with race round indicators
- **Driver/team cards** with win/podium bars
- **Standings tower** with points bars
- Works offline (self-contained HTML + embedded JS/CSS)

## Limits

- Winners are noisy — judge against baselines: pole sitter, championship leader, last winner
- Grid penalties and weather not modelled
- Pre-qualifying forecast uses lineup from last race
- Race pace from laps is rough (no tyre/fuel correction)
- New circuits start with no history
- **Probabilities are statistical estimates, not betting advice**

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `fastf1` | ≥3.4 | F1 data library |
| `pandas` | ≥2.0 | Data manipulation |
| `numpy` | ≥1.24 | Numerical computing |
| `scikit-learn` | ≥1.3 | Machine learning |
| `matplotlib` | ≥3.7 | Charting |

## Development

```bash
# Run tests (demo mode)
python run.py --demo --backtest-from 2024 --start 2023

# Lint
pip install ruff
ruff check .

# Type checking (optional)
pip install mypy
mypy *.py
```

## License

MIT License — see [LICENSE](LICENSE) for details.

Built by the F1 Predictor project.