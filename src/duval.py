"""Duval Triangle 1 (CH4 / C2H4 / C2H2) geometry and classification.

Region boundaries follow the published Duval Triangle 1 definitions
(M. Duval, "A Review of Faults Detectable by Gas-in-Oil Analysis in
Transformers", IEEE Electrical Insulation Magazine, 2002; consistent with
IEC 60599 and the graphical method referenced by IEEE C57.104-2019).
Boundary values used:

    %CH4  = 98                      (PD)
    %C2H2 = 4, 13, 15, 29
    %C2H4 = 20, 23, 40, 50

Two independent representations are kept and cross-validated:

  1. RULES           - interval tests on the three percentages (used for
                       classification in the pipeline; fast and exact).
  2. REGION_VERTICES - explicit polygon vertices in ternary percent space
                       (used for drawing; validated against the rules with
                       a dense Monte-Carlo sample in `validate_geometry`).

Ternary orientation (canonical Duval rendering, axes increase clockwise):

    %CH4  apex at the TOP           (axis up the left edge)
    %C2H4 corner at the BOTTOM-LEFT (axis right-to-left along the bottom)
    %C2H2 corner at the BOTTOM-RIGHT(axis down the right edge)

so T1/T2 hug the left edge, T3 sits in the bottom-left corner, D1 on the
right, D2 lower-middle-right, DT across the middle, PD a sliver at the apex.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

SQRT3_2 = math.sqrt(3.0) / 2.0

# ---------------------------------------------------------------------------
# Region polygons, vertices as (%CH4, %C2H4, %C2H2), each summing to 100.
# ---------------------------------------------------------------------------
REGION_VERTICES: Dict[str, List[Tuple[float, float, float]]] = {
    "PD": [(100, 0, 0), (98, 2, 0), (98, 0, 2)],
    "T1": [(98, 2, 0), (80, 20, 0), (76, 20, 4), (96, 0, 4), (98, 0, 2)],
    "T2": [(80, 20, 0), (50, 50, 0), (46, 50, 4), (76, 20, 4)],
    "T3": [(50, 50, 0), (0, 100, 0), (0, 85, 15), (35, 50, 15), (46, 50, 4)],
    "DT": [(96, 0, 4), (76, 20, 4), (46, 50, 4), (35, 50, 15), (0, 85, 15),
           (0, 71, 29), (31, 40, 29), (47, 40, 13), (87, 0, 13)],
    "D2": [(0, 71, 29), (0, 23, 77), (64, 23, 13), (47, 40, 13), (31, 40, 29)],
    "D1": [(0, 23, 77), (0, 0, 100), (87, 0, 13), (64, 23, 13)],
}

REGION_INFO: Dict[str, Dict[str, str]] = {
    "PD": {"name": "Partial discharges",
           "desc": "Corona-type partial discharges in gas-filled voids."},
    "T1": {"name": "Thermal fault < 300 \u00b0C",
           "desc": "Low-temperature overheating; paper browning, mild hot-spotting, often load-related."},
    "T2": {"name": "Thermal fault 300\u2013700 \u00b0C",
           "desc": "Mid-range thermal fault; paper carbonization and/or hot metal surfaces \u2014 a developing localized hot spot."},
    "T3": {"name": "Thermal fault > 700 \u00b0C",
           "desc": "Severe overheating of metal or oil with heavy carbonization; prompt engineering attention required."},
    "D1": {"name": "Low-energy discharges",
           "desc": "Sparking or tracking discharges of limited energy."},
    "D2": {"name": "High-energy discharges",
           "desc": "Arcing with significant energy; typically the most severe electrical fault class."},
    "DT": {"name": "Thermal + discharge mix",
           "desc": "Indications of combined thermal and electrical activity."},
}

# Interior label anchors as (%CH4, %C2H4, %C2H2), for rendering only.
REGION_LABEL_PCT: Dict[str, Tuple[float, float, float]] = {
    "T1": (87, 10, 3),
    "T2": (63, 35, 2),
    "T3": (24, 70, 6),
    "DT": (52, 40, 8),
    "D1": (15, 8, 77),
    "D2": (15, 32, 53),
    # PD is a 2%-tall sliver; the frontend labels it with a leader line.
}


def normalize_ppm(ch4: float, c2h4: float, c2h2: float) -> Tuple[float, float, float]:
    """ppm -> Duval percentages (%CH4, %C2H4, %C2H2). Raises if all zero."""
    total = ch4 + c2h4 + c2h2
    if total <= 0:
        raise ValueError("Duval percentages undefined: CH4 + C2H4 + C2H2 <= 0")
    return 100.0 * ch4 / total, 100.0 * c2h4 / total, 100.0 * c2h2 / total


def classify_pct(m: float, e: float, a: float) -> str:
    """Classify a point given percentages (m=%CH4, e=%C2H4, a=%C2H2).

    Interval tests transcribed from the published Duval Triangle 1 zone
    limits. Boundary ownership (<= vs <) matches the polygon edges above;
    `validate_geometry` checks the two representations agree.
    """
    if m >= 98:
        return "PD"
    if a < 4 and e < 20:
        return "T1"
    if a < 4 and e < 50:          # 20 <= e < 50
        return "T2"
    if a < 15 and e >= 50:
        return "T3"
    if a >= 13 and e <= 23:
        return "D1"
    if a >= 13 and e <= 40:       # 23 < e <= 40
        return "D2"
    if a >= 29 and e > 40:
        return "D2"
    return "DT"


def classify_ppm(ch4: float, c2h4: float, c2h2: float) -> str:
    return classify_pct(*normalize_ppm(ch4, c2h4, c2h2))


def pct_to_xy(m: float, e: float, a: float) -> Tuple[float, float]:
    """Ternary percent -> unit-side cartesian (canonical orientation).

    C2H4 corner (0,0), C2H2 corner (1,0), CH4 apex (0.5, sqrt(3)/2).
    y increases upward (the frontend flips for screen coordinates).
    """
    x = (a + 0.5 * m) / 100.0
    y = SQRT3_2 * m / 100.0
    return x, y


def region_polygons_xy() -> Dict[str, List[Tuple[float, float]]]:
    return {r: [pct_to_xy(*v) for v in verts] for r, verts in REGION_VERTICES.items()}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _point_in_polygon(x: float, y: float, poly: List[Tuple[float, float]]) -> bool:
    """Standard ray casting."""
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def _polygon_area(poly: List[Tuple[float, float]]) -> float:
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def validate_geometry(n_samples: int = 120_000, seed: int = 7) -> Dict[str, float]:
    """Cross-check polygons against the rule classifier.

    1. Every polygon vertex sums to 100.
    2. Region areas tile the full triangle (sum equals sqrt(3)/4).
    3. For uniformly sampled interior points, the rule-based class matches
       the unique containing polygon.
    Raises AssertionError on any failure; returns summary stats.
    """
    import numpy as np

    for region, verts in REGION_VERTICES.items():
        for v in verts:
            assert abs(sum(v) - 100.0) < 1e-9, f"{region} vertex {v} does not sum to 100"

    polys = region_polygons_xy()
    area_sum = sum(_polygon_area(p) for p in polys.values())
    full = math.sqrt(3.0) / 4.0
    assert abs(area_sum - full) < 1e-9, f"region areas {area_sum} != triangle {full}"

    rng = np.random.default_rng(seed)
    pts = rng.dirichlet((1.0, 1.0, 1.0), size=n_samples) * 100.0  # (m, e, a)
    mismatches = 0
    multi_or_none = 0
    for m, e, a in pts:
        rule = classify_pct(m, e, a)
        x, y = pct_to_xy(m, e, a)
        hits = [r for r, p in polys.items() if _point_in_polygon(x, y, p)]
        if len(hits) != 1:
            multi_or_none += 1      # only possible within float-eps of a boundary
            continue
        if hits[0] != rule:
            mismatches += 1
    assert mismatches == 0, f"{mismatches} rule/polygon disagreements"
    assert multi_or_none <= max(3, n_samples // 20_000), (
        f"{multi_or_none} points not in exactly one polygon")
    return {"samples": float(n_samples), "boundary_skipped": float(multi_or_none),
            "area": area_sum}


if __name__ == "__main__":
    stats = validate_geometry()
    print(f"Duval geometry OK \u2014 {int(stats['samples'])} random points, "
          f"{int(stats['boundary_skipped'])} boundary-ambiguous, "
          f"tiled area {stats['area']:.6f}")
