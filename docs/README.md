# F1 Race Predictor

A statistical model that predicts win and podium probabilities for Formula 1 Grand Prix events using historical race data.

## Project Structure

```
F1_Predictor/
├── config.py           # Configuration settings
├── data.py             # Data loading and preprocessing
├── features.py         # Feature engineering
├── model.py            # Model training and prediction
├── plots.py            # Chart generation
├── report.py           # HTML report generation
├── run.py              # Main entry point
├── synth.py            # Synthetic data generation (demo mode)
├── build_site.py       # PITWALL site builder
├── requirements.txt    # Python dependencies
├── .gitignore          # Git ignore patterns
├── data/               # Input data directory
│   ├── race_results.csv    # Cached race results
│   ├── skipped.csv         # Skipped races
│   └── upcoming_race.csv   # Next race details
├── dashboard/          # Interactive dashboard
│   ├── index.html        # Dashboard UI
│   ├── dashboard.js      # Frontend logic
│   ├── styles.css        # Styling
│   ├── generate.py       # Dashboard data generator
│   └── data/             # Dashboard data files
├── docs/               # Documentation
│   └── README.md         # This file
└── output/             # Generated outputs (git-ignored)
    ├── report.html     # Main prediction report
    ├── predictions.csv # Win/podium probabilities
    ├── backtest_*.csv # Backtesting results
    └── *.png           # Generated charts
```

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```bash
# Basic run - download new races, train model, generate report
python run.py

# Development mode with all options
python run.py [options]
```

## Command Line Options

| Flag | Description |
|------|-------------|
| `--with-pace` | Adds race-pace features from lap data (slow once: loads laps for every race) |
| `--no-backtest` | Skips the walk-forward backtest (cuts runtime from ~3 min to seconds) |
| `--backtest-from 2022` | First season to backtest (default: last 3 seasons) |
| `--retrain-every 1` | Refit before every backtested race (exact but slower; default 3) |
| `--start 2020` | First season used for training (default 2018) |
| `--half-life 30` | How fast old races fade from training, in races (default 45) |
| `--offline` | Use cached CSVs only, no network |
| `--demo` | Run on generated demo data (invented teams/drivers) |
| `--refresh` | Re-download everything |

## How the Model Works

### Before Qualifying
The model uses:
- Driver form (recent finishes, podium rate, DNF rate)
- Car strength (team results, qualifying gap, Elo ratings)
- Track history (past driver/team performance at this circuit)
- Championship state (points, wins, gaps)

### After Qualifying
Adds:
- Grid position
- Qualifying pace and gaps

The model predicts **win probability** (sums to 100% over drivers) and **podium probability** (sums to 300%).

## What Gets Generated

### Charts (`output/`)
- `win_probabilities` - Win and podium chances per driver
- `track_history` - Past performance at this circuit
- `standings_drivers` / `standings_teams` - Championship tables
- `points_progression` - Season points timeline
- `recent_form` - Driver performance trends
- `team_strength` - Constructor performance ratings
- `backtest_accuracy` - Model validation
- `calibration` - Prediction reliability
- `feature_importance` - What drives predictions

### Data (`output/`)
- `predictions.csv` - Current race probabilities
- `backtest_by_race.csv` - Race-by-race backtest results
- `backtest_summary.csv` - Overall model performance

## Limits

- Winners are noisy. Judge against baselines: pole sitter, championship leader, last winner
- Grid penalties and weather not modelled
- Pre-qualifying forecast uses lineup from last race
- Race pace from laps is rough (no tyre/fuel correction)
- New circuits start with no history

## Dashboard

The dashboard is auto-generated when you run the predictor. The `output/` folder contains the data and images that power both the main report and the interactive dashboard.

### Viewing the Dashboard

**Main Report (offline):**
- Open `output/report.html` directly in your browser

**Interactive Dashboard:**
```bash
# Serve the dashboard
python -m http.server 8000 --directory dashboard
# OR serve the whole project
python -m http.server 8000
```

Then open `http://localhost:8000` in your browser.

### Regenerating Dashboard Data

After running predictions, regenerate dashboard data:
```bash
python run.py  # This auto-generates the dashboard too
```

## Dependencies

- fastf1>=3.4 - F1 data library
- pandas>=2.0 - Data manipulation
- numpy>=1.24 - Numerical computing
- scikit-learn>=1.3 - Machine learning
- matplotlib>=3.7 - Charting

## License

Built by the F1 Predictor project.