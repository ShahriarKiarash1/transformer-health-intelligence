"""Runnable without pytest:  python -m tests.test_duval"""
from src import duval


def test_known_points():
    # (%CH4, %C2H4, %C2H2) -> expected region (hand-checked against the
    # published Duval Triangle 1 zone limits).
    cases = [
        ((99.0, 0.5, 0.5), "PD"),
        ((90.0, 8.0, 2.0), "T1"),
        ((85.0, 10.0, 5.0), "DT"),   # C2H2 above 4% -> out of T1 into DT band
        ((60.0, 38.0, 2.0), "T2"),
        ((30.0, 65.0, 5.0), "T3"),
        ((25.0, 61.0, 14.0), "T3"),  # C2H2 just under 15% at high C2H4
        ((20.0, 55.0, 25.0), "DT"),  # C2H2 15-29% at high C2H4 -> DT
        ((10.0, 60.0, 30.0), "D2"),
        ((10.0, 35.0, 55.0), "D2"),
        ((20.0, 10.0, 70.0), "D1"),
        ((80.0, 10.0, 10.0), "DT"),
        ((70.0, 10.0, 20.0), "D1"),  # C2H2 >= 13, C2H4 <= 23
    ]
    for (m, e, a), expected in cases:
        got = duval.classify_pct(m, e, a)
        assert got == expected, f"({m},{e},{a}) -> {got}, expected {expected}"


def test_ppm_normalization():
    m, e, a = duval.normalize_ppm(50, 30, 20)
    assert abs(m - 50) < 1e-9 and abs(e - 30) < 1e-9 and abs(a - 20) < 1e-9
    # Realistic thermal-fault sample: CH4 170, C2H4 235, C2H2 3.4 -> T3
    assert duval.classify_ppm(170, 235, 3.4) == "T3"
    # Healthy sample: CH4 25, C2H4 4.5, C2H2 0.2 -> T1
    assert duval.classify_ppm(25, 4.5, 0.2) == "T1"


def test_xy_transform():
    # Corners of the triangle (canonical orientation: axes increase clockwise).
    assert duval.pct_to_xy(0, 100, 0) == (0.0, 0.0)          # C2H4, bottom-left
    x, y = duval.pct_to_xy(0, 0, 100)                         # C2H2, bottom-right
    assert abs(x - 1.0) < 1e-12 and abs(y) < 1e-12
    x, y = duval.pct_to_xy(100, 0, 0)                         # CH4 apex
    assert abs(x - 0.5) < 1e-12 and abs(y - duval.SQRT3_2) < 1e-12


def test_geometry():
    stats = duval.validate_geometry(n_samples=120_000)
    assert stats["boundary_skipped"] <= 6


def run_all():
    for fn in (test_known_points, test_ppm_normalization, test_xy_transform, test_geometry):
        fn()
        print(f"PASS  {fn.__name__}")
    print("All Duval tests passed.")


if __name__ == "__main__":
    run_all()
