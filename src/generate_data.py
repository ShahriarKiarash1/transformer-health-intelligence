"""Synthetic DGA history for one fictional transformer (TX-1047).

Design
------
Biweekly oil samples, Jan 2022 -> Aug 2026 (~122 records). Each gas follows
a smooth "story" curve defined by phase anchor points and interpolated with
a shape-preserving monotone cubic (PCHIP), then perturbed with:

  * AR(1)-correlated lognormal measurement/process noise (consecutive lab
    results are correlated in practice),
  * a mild seasonal loading effect (thermal gassing peaks in late July),
  * a few small transient loading events with 2-sample decay.

The narrative encoded by the anchors (a slowly developing thermal fault):

  2022        stable, all gases within typical limits           (Duval T1)
  2023        C2H4 begins a persistent upward drift             (T1, trending)
  late 2023   crosses the %C2H4 = 20 boundary                   (enters T2)
  2024-2025   sustained hot-spot gassing, C2H4 dominant         (through T2)
  early 2026  crosses %C2H4 = 50                                (enters T3)

C2H2 stays ~1% of the Duval gases throughout: the fault is thermal, not a
discharge. Everything is reproducible from SEED.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator

SEED = 42
TRANSFORMER_ID = "TX-1047"
START = "2022-01-05"
END = "2026-08-26"          # sampling stops at the last biweekly date <= END
STEP_DAYS = 14

# Anchor dates for the story curves (PCHIP knots).
_ANCHOR_DATES = [
    "2022-01-05", "2022-07-01", "2023-01-01", "2023-07-01", "2024-01-01",
    "2024-07-01", "2025-01-01", "2025-07-01", "2026-01-01", "2026-09-01",
]

# ppm at each anchor date.
_ANCHORS = {
    "ch4":  [24,   25,   26,   30,   38,   55,   78,   105,  140,  176],
    "c2h4": [4.2,  4.5,  5.0,  6.5,  11,   22,   40,   78,   128,  245],
    "c2h2": [0.20, 0.20, 0.25, 0.30, 0.40, 0.60, 0.90, 1.40, 2.20, 3.50],
    "h2":   [31,   32,   34,   38,   46,   60,   78,   98,   122,  150],
    "c2h6": [16,   17,   18,   21,   27,   35,   43,   49,   52,   53],
    "co":   [260,  270,  285,  300,  330,  370,  420,  480,  545,  615],
    "co2":  [2150, 2200, 2300, 2450, 2700, 3050, 3500, 4050, 4750, 5550],
}

# AR(1) lognormal noise: sigma (log-space), common autocorrelation phi.
_NOISE_SIGMA = {"ch4": 0.05, "c2h4": 0.07, "c2h2": 0.11,
                "h2": 0.06, "c2h6": 0.06, "co": 0.04, "co2": 0.035}
_NOISE_PHI = 0.35

# Seasonal loading effect (log-space amplitude), peak late July (day 205).
_SEASONAL_AMP = {"ch4": 0.03, "c2h4": 0.035, "c2h2": 0.02,
                 "h2": 0.03, "c2h6": 0.025, "co": 0.02, "co2": 0.015}
_SEASONAL_PEAK_DOY = 205

_GAS_ORDER = ["h2", "ch4", "c2h2", "c2h4", "c2h6", "co", "co2"]
_CSV_HEADER = {"h2": "H2", "ch4": "CH4", "c2h2": "C2H2", "c2h4": "C2H4",
               "c2h6": "C2H6", "co": "CO", "co2": "CO2"}


def generate(seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(START, END, freq=f"{STEP_DAYS}D")
    n = len(dates)
    t = dates.map(pd.Timestamp.toordinal).to_numpy(dtype=float)
    anchor_t = np.array([pd.Timestamp(d).toordinal() for d in _ANCHOR_DATES], dtype=float)

    # Seasonal multiplier basis (shared shape, per-gas amplitude).
    doy = dates.dayofyear.to_numpy(dtype=float)
    season = np.cos(2 * np.pi * (doy - _SEASONAL_PEAK_DOY) / 365.25)

    # A few small transient loading events (combustible-gas bumps that decay).
    event_idx = rng.choice(np.arange(12, n - 10), size=3, replace=False)
    event_mag = rng.uniform(0.08, 0.14, size=3)          # log-space bump
    event_curve = np.zeros(n)
    for k, u in zip(event_idx, event_mag):
        event_curve[k] += u
        event_curve[k + 1] += 0.45 * u

    data = {}
    for gas in _GAS_ORDER:
        base = PchipInterpolator(anchor_t, np.log(np.asarray(_ANCHORS[gas], dtype=float)))(t)

        eps = np.zeros(n)
        z = rng.standard_normal(n)
        sigma = _NOISE_SIGMA[gas]
        eps[0] = sigma * z[0]
        for i in range(1, n):
            eps[i] = _NOISE_PHI * eps[i - 1] + sigma * np.sqrt(1 - _NOISE_PHI ** 2) * z[i]

        log_v = base + eps + _SEASONAL_AMP[gas] * season
        if gas in ("ch4", "c2h4", "c2h6", "h2"):
            log_v += event_curve
        elif gas == "c2h2":
            log_v += 0.5 * event_curve

        v = np.exp(log_v)
        # Lab reporting resolution: 0.1 ppm for hydrocarbons/H2, 1 ppm for oxides.
        if gas in ("co", "co2"):
            v = np.round(v).astype(int)
        else:
            v = np.maximum(np.round(v, 1), 0.1)
        data[gas] = v

    df = pd.DataFrame({"timestamp": dates.strftime("%Y-%m-%d"),
                       "transformer_id": TRANSFORMER_ID,
                       **{gas: data[gas] for gas in _GAS_ORDER}})
    return df


def save_csv(df: pd.DataFrame, path: Path) -> None:
    out = df.rename(columns=_CSV_HEADER)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)


if __name__ == "__main__":
    frame = generate()
    target = Path(__file__).resolve().parents[1] / "data" / "synthetic_transformer_dga.csv"
    save_csv(frame, target)
    print(f"Wrote {len(frame)} samples -> {target}")
