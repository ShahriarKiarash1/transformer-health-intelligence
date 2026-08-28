"""Trend forecasting for the three Duval gases.

Model
-----
Per-gas exponential smoothing with additive trend (Holt / ETS) fitted on
LOG-concentrations:

  * log scale, because dissolved-gas generation under a developing fault is
    approximately multiplicative and log-modelling keeps forecasts positive;
  * exponential smoothing, because it weights recent behaviour most heavily,
    is standard for short-horizon condition trending, and every parameter is
    inspectable (level, trend, smoothing coefficients);
  * optional damped trend for conservative extrapolation (selected
    empirically; see pipeline output / README).

Prediction intervals come from the state-space form of the ETS model
(statsmodels ETSModel.get_prediction). Cross-gas dependence is preserved by
sampling Monte-Carlo trajectories with the correlation of the in-sample
one-step residuals, then propagating each draw through the Duval
normalization to obtain triangle-space uncertainty ellipses and region
probabilities.

This is trajectory decision support, NOT a failure-prediction model.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from . import duval

GASES = ("ch4", "c2h4", "c2h2")
Z80 = 1.2815515655446004          # z for a central 80% interval
CHI2_2DF_80 = 3.2188758248682006  # chi-square quantile, 2 dof, 0.80


def _fit_ets(y_log: np.ndarray, damped: bool):
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        # statsmodels' get_prediction needs a pandas index on the endog.
        model = ETSModel(pd.Series(y_log), error="add", trend="add",
                         damped_trend=damped)
        try:
            return model.fit(disp=False)
        except TypeError:                       # older statsmodels signature
            return model.fit()


@dataclass
class GasForecast:
    mean_log: np.ndarray       # (h,)
    sd_log: np.ndarray         # (h,)
    resid: np.ndarray          # in-sample one-step residuals
    params: Dict[str, float] = field(default_factory=dict)

    @property
    def mean_ppm(self) -> np.ndarray:
        return np.exp(self.mean_log)

    def interval_ppm(self) -> Dict[str, np.ndarray]:
        return {"lo": np.exp(self.mean_log - Z80 * self.sd_log),
                "hi": np.exp(self.mean_log + Z80 * self.sd_log)}


def forecast_gas(values_ppm: Sequence[float], horizon: int, damped: bool) -> GasForecast:
    y = np.log(np.asarray(values_ppm, dtype=float))
    res = _fit_ets(y, damped)
    n = len(y)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pred = res.get_prediction(start=n, end=n + horizon - 1)
        sf = pred.summary_frame(alpha=0.2)     # mean, pi_lower, pi_upper (80%)
    mean_log = sf["mean"].to_numpy()
    sd_log = (sf["pi_upper"].to_numpy() - sf["pi_lower"].to_numpy()) / (2 * Z80)
    keep = {}
    for name, val in zip(res.model.param_names, np.atleast_1d(res.params)):
        keep[name] = float(val)
    return GasForecast(mean_log=mean_log, sd_log=sd_log,
                       resid=np.asarray(res.resid, dtype=float), params=keep)


@dataclass
class TriangleForecast:
    horizon: int
    per_gas: Dict[str, GasForecast]
    median_pct: np.ndarray       # (h, 3) -> (%CH4, %C2H4, %C2H2)
    median_xy: np.ndarray        # (h, 2)
    ellipses_xy: List[np.ndarray]        # (h) list of (k, 2) 80% ellipses
    region_probs: List[Dict[str, float]]  # per step
    resid_corr: np.ndarray


def forecast_triangle(df: pd.DataFrame, horizon: int = 8, damped: bool = True,
                      n_draws: int = 1200, seed: int = 42,
                      ellipse_points: int = 40) -> TriangleForecast:
    per_gas = {g: forecast_gas(df[g].to_numpy(), horizon, damped) for g in GASES}

    # Cross-gas residual correlation (drop the burn-in first residual).
    R = np.vstack([per_gas[g].resid[1:] for g in GASES])
    corr = np.corrcoef(R)
    L = np.linalg.cholesky(corr + 1e-9 * np.eye(3))

    rng = np.random.default_rng(seed)
    median_pct, median_xy, ellipses, probs = [], [], [], []
    for h in range(horizon):
        mu = np.array([per_gas[g].mean_log[h] for g in GASES])
        sd = np.array([per_gas[g].sd_log[h] for g in GASES])
        z = rng.standard_normal((n_draws, 3)) @ L.T
        draws_ppm = np.exp(mu + z * sd)                       # (n, 3)

        m_pct = 100 * draws_ppm / draws_ppm.sum(axis=1, keepdims=True)
        xy = np.array([duval.pct_to_xy(*p) for p in m_pct])

        med_ppm = np.exp(mu)
        mm, ee, aa = duval.normalize_ppm(*med_ppm)
        median_pct.append((mm, ee, aa))
        median_xy.append(duval.pct_to_xy(mm, ee, aa))

        centre = xy.mean(axis=0)
        cov = np.cov(xy.T)
        evals, evecs = np.linalg.eigh(cov)
        evals = np.maximum(evals, 1e-12)
        theta = np.linspace(0, 2 * np.pi, ellipse_points, endpoint=False)
        circle = np.stack([np.cos(theta), np.sin(theta)])
        ell = (evecs @ (np.sqrt(evals * CHI2_2DF_80)[:, None] * circle)).T + centre
        ellipses.append(ell)

        labels = [duval.classify_pct(*p) for p in m_pct]
        uniq, counts = np.unique(labels, return_counts=True)
        probs.append({str(u): float(c) / n_draws for u, c in
                      sorted(zip(uniq, counts), key=lambda t: -t[1])})

    return TriangleForecast(horizon=horizon, per_gas=per_gas,
                            median_pct=np.array(median_pct),
                            median_xy=np.array(median_xy),
                            ellipses_xy=ellipses, region_probs=probs,
                            resid_corr=corr)


def backtest(df: pd.DataFrame, holdout: int = 6, damped: bool = True) -> Dict[str, Dict[str, float]]:
    """Refit on all-but-last `holdout` samples; compare against actuals and a
    persistence (last-value) baseline. Returns MAPE (%) per gas."""
    train, test = df.iloc[:-holdout], df.iloc[-holdout:]
    out: Dict[str, Dict[str, float]] = {}
    for g in GASES:
        fc = forecast_gas(train[g].to_numpy(), holdout, damped)
        actual = test[g].to_numpy(dtype=float)
        model_mape = float(np.mean(np.abs(fc.mean_ppm - actual) / actual) * 100)
        persist = float(train[g].iloc[-1])
        persist_mape = float(np.mean(np.abs(persist - actual) / actual) * 100)
        out[g] = {"model_mape": round(model_mape, 1),
                  "persistence_mape": round(persist_mape, 1)}
    return out
