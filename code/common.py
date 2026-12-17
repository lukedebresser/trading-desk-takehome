"""Shared helpers: paths, odds conversion, data loading."""
import os
import numpy as np
import pandas as pd

# np.where evaluates both branches, so e.g. +100/-100 odds trigger a harmless divide-by-zero
# warning in the branch that is not used. Silence it rather than print noise.
np.seterr(divide="ignore", invalid="ignore")
from scipy.special import logit, expit
from scipy.stats import norm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ANS = os.path.join(ROOT, "answers")
OUT = os.path.join(ROOT, "output")
os.makedirs(ANS, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

# Margin / total standard deviations.
# SIGMA_MARGIN: chosen so BOOK_A's moneyline and spread agree (evidence.py -> sigmas()).
# SIGMA_TOTAL: sd of season game totals AFTER removing each team's scoring level (17.8).
#   (The raw sd, 20.3, also counts the fact that some matchups are expected to score more
#   than others, which the line already knows -- using it overstated the uncertainty.)
#   Cross-check for the margin: the same team-effects fit on season margins gives 15.8.
SIGMA_MARGIN = 17.0
SIGMA_TOTAL = 17.8

# Feed ticks thrown away: BOOK_B g09 moneyline sides swapped (found by evidence.py -> bad_ticks()).
BAD_TICKS = {4077, 4080, 4082}

# Book weights for the fair price (logit space). Evidence: evidence.py -> books():
# BOOK_A's price predicts every book's price an hour ahead; BOOK_C trails A by 15-30 min.
BOOK_W = {"BOOK_A": 0.9, "BOOK_B": 0.1, "BOOK_C": 0.0}


def load(name, **kw):
    df = pd.read_csv(os.path.join(DATA, name + ".csv"), **kw)
    for c in ("ts", "tip"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], utc=True, format="ISO8601")
    return df


def implied(a):
    a = np.asarray(a, dtype=float)
    return np.where(a < 0, -a / (-a + 100.0), 100.0 / (a + 100.0))


def novig(a, b):
    pa, pb = implied(a), implied(b)
    return pa / (pa + pb)


def prob_to_american(p):
    p = np.asarray(p, dtype=float)
    return np.where(p >= 0.5, -100 * p / (1 - p), 100 * (1 - p) / p)


def american_to_decimal(a):
    a = np.asarray(a, dtype=float)
    return np.where(a < 0, 1 + 100 / -a, 1 + a / 100)


def decimal_to_american(d):
    d = np.asarray(d, dtype=float)
    return np.where(d >= 2, (d - 1) * 100, -100 / (d - 1))


def fair_spread_from(line, p_home_cover):
    """line is home's line (-5.5 = home must win by 6+). Returns fair home line (negative = favourite)."""
    mu = -line + SIGMA_MARGIN * norm.ppf(p_home_cover)
    return -mu


def fair_total_from(line, p_over):
    return line + SIGMA_TOTAL * norm.ppf(p_over)


def p_home_cover(fair_spread, line):
    """P(home covers `line`) given fair home spread."""
    mu = -fair_spread
    return 1 - norm.cdf((-line - mu) / SIGMA_MARGIN)


def p_over(fair_total, line):
    return 1 - norm.cdf((line - fair_total) / SIGMA_TOTAL)
