"""Paths, constants and team-name normalisation."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def set_dirs(data_dir, out_dir):
    """(Re)point every path. Other modules read these at call time via `import config as C`."""
    global DATA_DIR, OUT_DIR, CACHE_DIR, RESULTS_CSV, PACE_CSV, SKIPPED_CSV, UPCOMING_CSV, SYNTH_FLAG
    DATA_DIR = Path(data_dir)
    OUT_DIR = Path(out_dir)
    CACHE_DIR = DATA_DIR / "fastf1_cache"
    RESULTS_CSV = DATA_DIR / "race_results.csv"      # one row per driver per race
    PACE_CSV = DATA_DIR / "pace.csv"                 # optional race-pace table (needs --with-pace)
    SKIPPED_CSV = DATA_DIR / "skipped.csv"           # old events FastF1 has no results for
    UPCOMING_CSV = DATA_DIR / "upcoming_race.csv"    # lineup / qualifying of the next race
    SYNTH_FLAG = DATA_DIR / "SYNTHETIC"              # marks demo data so reports are labelled


set_dirs(os.environ.get("F1_DATA_DIR", ROOT / "data"),
         os.environ.get("F1_OUT_DIR", ROOT / "output"))

# ---- domain constants ------------------------------------------------------
# Years with big technical-regulation resets: team strength carries over much less.
REG_CHANGE_YEARS = {2014, 2017, 2022, 2026}

# Elo-style ratings (pairwise, finishing order based) - ts is copied from chess, don't as me why are these numbers there
ELO_START = 1500.0
ELO_K_DRIVER = 25.0
ELO_K_TEAM = 25.0
ELO_RETAIN_DRIVER = 0.85      # share of rating kept at a new season
ELO_RETAIN_TEAM = 0.65
ELO_RETAIN_TEAM_REGS = 0.30   # new regulations: mostly reset teams

# Model
HALF_LIFE_RACES = 45          # weight of race drops to half
POLE_PRIOR_RATE = 0.45        # how much pole-sitter wins at this circuit
POLE_PRIOR_STRENGTH = 3

# Team lineage so form carries over renames (checked in order, lower-case substrings)
_TEAM_RULES = [
    (("racing bulls", "alphatauri", "toro rosso", "visa cash app"), "Racing Bulls"),
    (("red bull",), "Red Bull Racing"),
    (("mercedes",), "Mercedes"),
    (("ferrari",), "Ferrari"),
    (("mclaren",), "McLaren"),
    (("williams",), "Williams"),
    (("haas",), "Haas F1 Team"),
    (("alpine", "renault"), "Alpine"),
    (("aston martin", "racing point", "force india"), "Aston Martin"),
    (("sauber", "alfa romeo", "audi"), "Audi"),
    (("cadillac",), "Cadillac"),
]


def canon_team(name): # team name cleaning, fuck Racing Bulls
    n = str(name).strip().lower()
    if n == "rb":
        return "Racing Bulls"
    for keys, canon in _TEAM_RULES:
        if any(k in n for k in keys):
            return canon
    return str(name).strip()