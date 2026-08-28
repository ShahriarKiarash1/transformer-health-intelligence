# Transformer Health Intelligence

AI-assisted dissolved gas analysis (DGA) for a single fictional power
transformer, **TX-1047**. Press play and watch 4.6 years of operating history
unfold on a Duval Triangle: a slow drift from stable operation, through a
persistent mid-range thermal fault, into the T3 (> 700 °C) region — then an
explicit hand-off to an AI forecast that projects where the trajectory is
heading over the next 16 weeks, with quantified uncertainty.

**All data in this project is synthetic.** It is generated programmatically
from a fixed random seed and contains no real asset, customer, or measurement
data of any kind. The demo illustrates *predictive decision support* — it does
not predict real transformer failures.

## Quick start

```bash
pip install -r requirements.txt
python run.py
```

`run.py` builds the dataset and forecast on first launch (a few seconds),
starts a local server, and opens the app at `http://127.0.0.1:8123/app/`.
Use `python run.py --rebuild` to force-regenerate everything and
`python run.py --no-browser` to serve without opening a window. Python 3.10+;
no database, no cloud services, no API keys. Tests: `python -m tests.test_duval`;
rebuild + verification tables: `python -m src.pipeline`.

## What the application demonstrates

A single-sample DGA reading answers "is this transformer in a fault region
*today*?" The point of this demo is that the **trajectory** carries far more
information than the latest point: TX-1047 spends years drifting within
"acceptable" territory before any single reading looks alarming. Animating the
history makes the drift legible in seconds, and the forecast extends it —
converting four years of biweekly lab results into one clear statement:
*ethylene generation is accelerating and ~94 % of simulated trajectories sit
in T3 within 16 weeks.*

## Architecture

```
transformer-ai-demo/
├── run.py                  # launcher: build if needed + local HTTP server
├── src/
│   ├── generate_data.py    # seeded synthetic DGA history (CSV)
│   ├── duval.py            # Duval Triangle 1 geometry + classification
│   ├── forecasting.py      # per-gas damped-trend ETS + Monte-Carlo propagation
│   └── pipeline.py         # assembles data/app_payload.json, runs validations
├── data/
│   ├── synthetic_transformer_dga.csv
│   └── app_payload.json    # everything the frontend renders
├── app/                    # zero-dependency HTML/CSS/JS frontend (pure SVG)
└── tests/test_duval.py
```

The original brief suggested Streamlit/Dash. I deviated deliberately: Python
does all modelling **offline** into a static JSON payload, and the animation
runs in a dependency-free vanilla-JS frontend. Streamlit's rerun model makes
smooth 60 fps playback (marker interpolation, trail growth, a timed forecast
hand-off) fragile, whereas a `requestAnimationFrame` loop over precomputed
data is simple, deterministic and reliable — the two qualities that matter
most in a recorded demo. Every visual is a pure function of one clock value,
so play, scrub and restart can never disagree.

## Synthetic data generation (`src/generate_data.py`)

Biweekly samples, 2022-01-05 → 2026-08-26 (122 records), seven gases
(H₂, CH₄, C₂H₂, C₂H₄, C₂H₆, CO, CO₂). Each gas follows a story curve defined
by phase anchor values and interpolated with a shape-preserving monotone cubic
(PCHIP) in log space, then perturbed with AR(1)-correlated lognormal noise
(consecutive lab results are correlated in practice), a mild seasonal loading
effect peaking in late July, and three small transient loading events with
decay. The encoded narrative: stable T1 behaviour through 2022; C₂H₄ begins a
persistent drift in 2023; the operating point crosses into T2 in late 2023 and
stays; ethylene becomes dominant through 2024–25; the point enters T3 in early
2026. C₂H₂ stays ≈ 1 % of the Duval gases throughout — a thermal fault
signature, not arcing. Everything is reproducible from `SEED = 42`.

## Duval Triangle 1 (`src/duval.py`)

The three hydrocarbons are normalized to percentages of their sum
(`%CH₄ + %C₂H₄ + %C₂H₂ = 100`) and plotted in ternary coordinates with the
canonical orientation (axes increase clockwise): CH₄ at the apex, C₂H₄ at the
bottom-left corner, C₂H₂ at the bottom-right. Zone limits follow the published
Duval Triangle 1 definitions (M. Duval, *IEEE Electrical Insulation Magazine*,
2002; consistent with IEC 60599 and the graphical method referenced in IEEE
C57.104-2019):

| Zone | Definition |
|------|-----------|
| PD | %CH₄ ≥ 98 |
| T1 | %C₂H₂ < 4 and %C₂H₄ < 20 |
| T2 | %C₂H₂ < 4 and 20 ≤ %C₂H₄ < 50 |
| T3 | %C₂H₂ < 15 and %C₂H₄ ≥ 50 |
| D1 | %C₂H₂ ≥ 13 and %C₂H₄ ≤ 23 |
| D2 | %C₂H₂ ≥ 13 and 23 < %C₂H₄ ≤ 40, or %C₂H₂ ≥ 29 and %C₂H₄ > 40 |
| DT | remainder (mixed thermal/electrical) |

Two independent representations are kept — interval rules (used for
classification) and explicit polygons (used for drawing) — and
`duval.validate_geometry()` cross-checks them with a 120 000-point Monte-Carlo
sample plus an exact area-tiling check on every build. One published caveat is
honored in the app's logic: the triangle always returns *some* fault class,
even for healthy oil, so the risk level shown in the UI is driven by absolute
concentrations and trends against IEEE-style typical limits, not by the region
label alone.

## Predictive model (`src/forecasting.py`)

**Model.** One damped-trend exponential smoothing model (ETS A,Ad — Holt's
method with a damping parameter) per gas, fitted on **log** concentrations via
`statsmodels`. **Features.** Each gas's own history only — deliberately: the
model is meant to formalize exactly what a DGA engineer does when trending a
gas, so every parameter (level, trend, smoothing and damping coefficients) is
inspectable. Log-modelling reflects the roughly multiplicative growth of
fault gassing and keeps forecasts positive. **Horizon.** 8 biweekly steps =
16 weeks. **Uncertainty.** 80 % prediction intervals come from the model's
state-space form; 1 200 Monte-Carlo trajectories per step (correlated across
gases using the in-sample residual correlation) are pushed through the Duval
normalization to obtain triangle-space uncertainty ellipses and per-step
**region probabilities** — that is how "94 % of trajectories in T3" is
computed, since the triangle transform is nonlinear.

**Why this model.** A 122-point series does not support deep learning, and
pretending otherwise would be fake sophistication. ETS is the standard
short-horizon trending baseline, is fully explainable, and demonstrably beats
naive persistence here. Holding out the last 6 samples and forecasting them:

| Gas | ETS MAPE | Persistence MAPE |
|-----|---------:|-----------------:|
| CH₄ | 13.4 % | 16.1 % |
| C₂H₄ | 7.8 % | 14.5 % |
| C₂H₂ | 6.9 % | 11.0 % |

The damped variant is used (fitted damping ≈ 0.98, i.e. the data itself says
the trend is highly persistent) as the conservative choice; the undamped fit
backtests similarly and projects slightly faster growth.

**Limitations.** The model extrapolates the fitted trend; it cannot anticipate
regime changes (load steps, repairs, oil treatment), does not diagnose root
cause, and is univariate per gas apart from residual correlation. Framing
throughout is *trajectory decision support* — prioritize sampling and
inspection — never failure prediction.

## Application logic notes

Diagnostic **phase** ("Stable operation" → "Early change detected" →
"Persistent degradation" → "Elevated fault signature") and **risk**
(Normal / Watch / Elevated / High) are latched with small persistence
requirements (e.g. three consecutive samples with 180-day C₂H₄ growth ≥ 24 %
to declare early change), mirroring how condition assessments are held open
until reviewed rather than flapping with lab noise. The raw per-sample Duval
class is still shown unlatched. With the shipped seed the milestones land at:
**Watch** 2023-03-29 · sustained shift into T2 confirmed 2023-10-11 ·
**Elevated** 2025-02-26 · first T3 sample 2026-02-11 · **High** 2026-02-25 ·
forecast hand-off 2026-08-26 with P(T3 at +16 weeks) ≈ 94 %. `src/pipeline.py` asserts on every build that
phases/risk are monotone, the history ends in T3, and the final forecast step
has P(T3) > 0.5.

## Known limitations

Synthetic data is smoother than real fleets (one asset, no sensor dropouts,
no oil-change discontinuities, no missing samples); Duval diagnosis is not
meaningful at very low gas concentrations (handled in risk logic, worth
repeating); the forecast is a trend model with the caveats above; and the UI
is tuned for a laptop-resolution demo rather than fleet-scale operations.

## Data disclaimer

Every number in `data/` is generated by `src/generate_data.py` from a fixed
seed. No real transformer, utility, customer, or proprietary information is
present anywhere in this repository.
