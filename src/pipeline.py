"""Build everything the app needs: CSV + data/app_payload.json.

Steps: generate synthetic history -> classify each sample on Duval Triangle 1
-> derive trend metrics, narrative phase, and risk level -> fit the forecast
model and propagate it into triangle space -> run validations -> write JSON.

Phase and risk are LATCHED (monotone non-decreasing) with small persistence
requirements, mirroring how condition assessments are held open until
reviewed; raw Duval classification per sample is still reported unlatched.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from . import duval
from .forecasting import GASES, backtest, forecast_triangle
from .generate_data import STEP_DAYS, TRANSFORMER_ID, generate, save_csv

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "synthetic_transformer_dga.csv"
PAYLOAD_PATH = ROOT / "data" / "app_payload.json"

HORIZON = 8                      # biweekly steps -> 16 weeks
DAMPED = True

# IEEE C57.104-style "typical value" screening limits (ppm). CO2 uses the
# more recent, relaxed guidance for in-service units.
TYPICAL = {"h2": 100, "ch4": 120, "c2h2": 1, "c2h4": 50, "c2h6": 65,
           "co": 350, "co2": 5000}

GROWTH_WINDOW = 13               # samples (~182 days)
TREND_FLAG_PCT = 24.0            # C2H4 growth over the window, percent

PHASE_NAMES = {1: "Stable operation", 2: "Early change detected",
               3: "Persistent degradation", 4: "Elevated fault signature"}
RISK_NAMES = {0: "Normal", 1: "Watch", 2: "Elevated", 3: "High"}

REGION_COLORS = {"PD": "#8ee6c2", "T1": "#f6cf6b", "T2": "#f79d51",
                 "T3": "#f4604d", "DT": "#b18cf2", "D2": "#5f86f2",
                 "D1": "#63b8e8"}


def _round(o, nd=4):
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, dict):
        return {k: _round(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_round(v, nd) for v in o]
    if isinstance(o, (np.floating,)):
        return round(float(o), nd)
    if isinstance(o, (np.integer,)):
        return int(o)
    return o


def _growth(series: np.ndarray, i: int, w: int = GROWTH_WINDOW):
    if i < w or series[i - w] <= 0:
        return None
    return (series[i] / series[i - w] - 1.0) * 100.0


def _interpretation(phase: int, region: str, e_ppm: float, pct_e: float, g180) -> str:
    g = f"{g180:+.0f}%" if g180 is not None else "n/a"
    if phase == 1:
        return ("All key gases are within typical limits and flat. The operating point "
                "sits in T1 with no meaningful trend \u2014 consistent with normal ageing. "
                "Routine sampling cadence is appropriate.")
    if phase == 2:
        return (f"Absolute levels are still unremarkable, but C\u2082H\u2084 is {g} over the "
                "last 180 days and the trajectory is drifting toward the T1/T2 boundary. "
                "A single snapshot reading would miss this. Increased sampling frequency "
                "is warranted.")
    if phase == 3:
        return (f"The operating point has moved into T2 and stayed there \u2014 a developing "
                f"thermal fault in the 300\u2013700 \u00b0C range. C\u2082H\u2084 ({e_ppm:.0f} ppm, {g} per "
                "180 days) is now the dominant growth gas, consistent with a localized hot spot.")
    inside_t3 = region == "T3"
    head = ("The operating point has crossed into T3 (> 700 \u00b0C)"
            if inside_t3 else
            "Ethylene generation is accelerating and the trajectory is pressing toward T3 (> 700 \u00b0C)")
    return (f"{head}: C\u2082H\u2084 is {e_ppm:.0f} ppm \u2014 {pct_e:.0f}% of the Duval gases \u2014 "
            "with only trace C\u2082H\u2082, supporting a severe thermal fault rather than arcing. "
            "Condition assessment and load review are advised.")


def build_payload() -> dict:
    df = generate()
    save_csv(df, CSV_PATH)
    dates = pd.to_datetime(df["timestamp"])
    day0 = dates.iloc[0]

    e_series = df["c2h4"].to_numpy(dtype=float)
    n = len(df)

    # Per-sample classification + metrics -----------------------------------
    pcts, xys, regions, growths = [], [], [], []
    for i, r in df.iterrows():
        m, e, a = duval.normalize_ppm(r.ch4, r.c2h4, r.c2h2)
        pcts.append((m, e, a))
        xys.append(duval.pct_to_xy(m, e, a))
        regions.append(duval.classify_pct(m, e, a))
        growths.append(_growth(e_series, i))

    thermal_plus = [reg in ("T2", "T3", "DT", "D1", "D2", "PD") for reg in regions]
    t3ish = [reg == "T3" for reg in regions]

    phases, risks = [], []
    phase, risk = 1, 0
    for i in range(n):
        m, e, a = pcts[i]
        g = growths[i]
        exceeds = sum(1 for gas, lim in TYPICAL.items() if float(df.iloc[i][gas]) > lim)

        recent_g = growths[max(0, i - 2):i + 1]
        if phase < 2 and len(recent_g) == 3 and \
           all(x is not None and x >= TREND_FLAG_PCT for x in recent_g):
            phase = 2
        if phase < 3 and i >= 2 and all(thermal_plus[i - 2:i + 1]):
            phase = 3
        if phase < 4 and ((i >= 1 and pcts[i][1] >= 42 and pcts[i - 1][1] >= 42) or t3ish[i]):
            phase = 4
        phases.append(phase)

        if risk < 1 and (phase >= 2 or exceeds >= 1):
            risk = 1
        if risk < 2 and phase >= 3 and float(df.iloc[i]["c2h4"]) > TYPICAL["c2h4"] and \
           i >= 1 and float(df.iloc[i - 1]["c2h4"]) > TYPICAL["c2h4"]:
            risk = 2
        if risk < 3 and i >= 1 and t3ish[i] and t3ish[i - 1]:
            risk = 3
        risks.append(risk)

    samples = []
    for i, r in df.iterrows():
        m, e, a = pcts[i]
        samples.append({
            "i": int(i),
            "date": r.timestamp,
            "days": int((dates.iloc[i] - day0).days),
            "gases": {g: float(r[g]) for g in ("h2", "ch4", "c2h2", "c2h4", "c2h6", "co", "co2")},
            "pct": {"ch4": m, "c2h4": e, "c2h2": a},
            "xy": list(xys[i]),
            "region": regions[i],
            "phase": phases[i],
            "phase_name": PHASE_NAMES[phases[i]],
            "risk": risks[i],
            "risk_name": RISK_NAMES[risks[i]],
            "g180": None if growths[i] is None else float(growths[i]),
            "interp": _interpretation(phases[i], regions[i], float(r.c2h4), e, growths[i]),
        })

    # Events ----------------------------------------------------------------
    events = []
    def first_at(pred, label, kind):
        for i in range(n):
            if pred(i):
                events.append({"date": samples[i]["date"], "days": samples[i]["days"],
                               "label": label, "kind": kind})
                return
    first_at(lambda i: phases[i] >= 2, "Early change detected", "phase")
    first_at(lambda i: phases[i] >= 3, "Sustained shift into T2", "phase")
    first_at(lambda i: phases[i] >= 4, "Elevated fault signature", "phase")
    first_at(lambda i: t3ish[i], "Enters T3", "phase")

    # Forecast --------------------------------------------------------------
    tf = forecast_triangle(df, horizon=HORIZON, damped=DAMPED)
    bt = backtest(df, holdout=6, damped=DAMPED)
    last_date = dates.iloc[-1]
    hist_end_days = samples[-1]["days"]

    fpoints = []
    for h in range(HORIZON):
        fdate = last_date + timedelta(days=STEP_DAYS * (h + 1))
        step = {"h": h + 1,
                "date": fdate.strftime("%Y-%m-%d"),
                "days": hist_end_days + STEP_DAYS * (h + 1),
                "gases": {}, "xy": list(tf.median_xy[h]),
                "pct": {"ch4": tf.median_pct[h][0], "c2h4": tf.median_pct[h][1],
                        "c2h2": tf.median_pct[h][2]},
                "region_probs": tf.region_probs[h],
                "region_mode": max(tf.region_probs[h], key=tf.region_probs[h].get),
                "ellipse": [list(p) for p in tf.ellipses_xy[h]]}
        for g in GASES:
            fc = tf.per_gas[g]
            iv = fc.interval_ppm()
            step["gases"][g] = {"mean": float(fc.mean_ppm[h]),
                                "lo": float(iv["lo"][h]), "hi": float(iv["hi"][h])}
        fpoints.append(step)

    final_probs = tf.region_probs[-1]
    p_t3 = round(100 * final_probs.get("T3", 0.0))
    end_label = (last_date + timedelta(days=STEP_DAYS * HORIZON)).strftime("%b %Y")
    forecast_summary = (
        f"Projecting each gas trend {HORIZON * 2} weeks forward, "
        f"C\u2082H\u2084 continues to outpace CH\u2084 and {p_t3}% of simulated trajectories sit in "
        f"T3 (> 700 \u00b0C) by {end_label}. The model extrapolates the fitted trend \u2014 it does "
        "not diagnose root cause. Recommended: confirmatory sampling and inspection planning.")

    events.append({"date": samples[-1]["date"], "days": hist_end_days,
                   "label": "AI forecast", "kind": "forecast"})

    gas_params = {g: {k: round(v, 4) for k, v in tf.per_gas[g].params.items()
                      if k in ("smoothing_level", "smoothing_trend", "damping_trend")}
                  for g in GASES}

    payload = {
        "meta": {
            "title": "Transformer Health Intelligence",
            "subtitle": "AI-assisted dissolved gas analysis \u00b7 early fault trajectory detection",
            "transformer_id": TRANSFORMER_ID,
            "asset_line": "345/138 kV \u00b7 448 MVA autotransformer \u00b7 in service 1998",
            "badge": "Synthetic demonstration data",
            "step_days": STEP_DAYS,
            "history_start": samples[0]["date"],
            "history_end": samples[-1]["date"],
            "hist_end_days": hist_end_days,
            "total_days": fpoints[-1]["days"],
            "typical_limits": TYPICAL,
        },
        "regions": [{
            "code": code,
            "name": duval.REGION_INFO[code]["name"],
            "desc": duval.REGION_INFO[code]["desc"],
            "color": REGION_COLORS[code],
            "poly": [list(duval.pct_to_xy(*v)) for v in verts],
            "label_xy": (list(duval.pct_to_xy(*duval.REGION_LABEL_PCT[code]))
                         if code in duval.REGION_LABEL_PCT else None),
        } for code, verts in duval.REGION_VERTICES.items()],
        "samples": samples,
        "events": events,
        "forecast": {
            "model": "Per-gas damped-trend exponential smoothing (ETS A,Ad) on log ppm",
            "model_short": "Damped-trend ETS \u00b7 log ppm \u00b7 80% interval",
            "horizon_steps": HORIZON,
            "horizon_weeks": HORIZON * 2,
            "points": fpoints,
            "final_region_probs": final_probs,
            "summary": forecast_summary,
            "backtest": bt,
            "gas_params": gas_params,
            "resid_corr": [[round(float(c), 3) for c in row] for row in tf.resid_corr],
        },
    }
    return _round(payload)


def main():
    stats = duval.validate_geometry(n_samples=30_000)
    payload = build_payload()

    s = payload["samples"]
    f = payload["forecast"]
    assert all(s[i]["days"] < s[i + 1]["days"] for i in range(len(s) - 1))
    assert all(s[i]["phase"] <= s[i + 1]["phase"] for i in range(len(s) - 1))
    assert all(s[i]["risk"] <= s[i + 1]["risk"] for i in range(len(s) - 1))
    assert s[-1]["region"] == "T3", "story should end inside T3"
    assert f["final_region_probs"].get("T3", 0) > 0.5
    assert len(f["points"]) == HORIZON

    PAYLOAD_PATH.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"Duval geometry check: {int(stats['samples'])} pts OK")
    print(f"Payload -> {PAYLOAD_PATH}  ({PAYLOAD_PATH.stat().st_size/1024:.0f} kB)")
    print(f"Samples: {len(s)}   history: {payload['meta']['history_start']} .. "
          f"{payload['meta']['history_end']}")
    print("Events:")
    for ev in payload["events"]:
        print(f"  {ev['date']}  {ev['label']}")
    print("Final forecast region probs:", f["final_region_probs"])
    print("Backtest MAPE% (model vs persistence):", f["backtest"])
    tr = [(s[0], s[-1]) for s in [[x["date"], x["risk_name"]] for x in payload["samples"]]]
    seen = []
    for d, r in tr:
        if not seen or seen[-1][1] != r:
            seen.append((d, r))
    print("Risk transitions:", seen)



if __name__ == "__main__":
    main()
