"""Verify grouping, viable pairing, PCA geometry and bounded nonlinear fits."""

import numpy as np
import pytest

from platelume import profiles
from platelume.qc import Policy


def record(*, value, unit="u1", assay="hibit", pair="", compound="A", dose=1):
    """Build an individual technical measurement."""
    return dict(
        role="sample",
        assay=assay,
        unit=unit,
        plate_id=unit + assay,
        group="G",
        pair=pair,
        flags="",
        pct_dmso=value,
        compound=compound,
        dose_um=dose,
    )


def test_technical_wells_have_equal_unit_weight():
    """Two technical wells must not double the influence of the first biological unit."""
    rows = [
        record(value=10),
        record(value=30),
        record(value=80, unit="u2"),
        record(value=None, unit="u3"),
    ]
    pairs, units, doses = profiles.summarise(wells=rows, policy=Policy())
    assert not pairs and len(units) == 3 and units[0]["pct_dmso"] == 20
    assert doses[0]["pct_dmso"] == 50 and doses[0]["units_valid"] == 2
    assert doses[0]["units_total"] == 3 and doses[0]["sd"] == pytest.approx(np.sqrt(1800))
    assert doses[0]["pair_status"] == "unpaired" and doses[0]["valid_wells"] == 3


def test_pairing():
    """Match only the intended compound and concentration, including absent or low partners."""
    rows = [
        record(value=75, pair="p1"),
        record(value=35, pair="p1", assay="viability"),
        record(value=100, pair="p1", assay="viability", dose=2),
        record(value=50, pair="p2"),
        record(value=70, pair="p2", assay="viability"),
    ]
    pairs = profiles.match_viability(records=rows, policy=Policy())
    assert [r["status"] for r in pairs] == ["low_viability_signal", "missing_partner", "paired"]
    assert pairs[0]["hibit_pct"] == 75 and pairs[0]["viability_pct"] == 35
    assert pairs[1]["hibit_n"] == 0


@pytest.mark.regression
def test_observed_curve():
    """Use logarithmic dose spacing for area and withhold a midpoint at three doses."""
    wells = [record(value=y, dose=d) for d, y in [(1, 100), (10, 50), (100, 25)]]
    _, _, doses = profiles.summarise(wells=wells, policy=Policy())
    (curve,) = profiles.curves(doses=doses)
    assert curve["log_area_mean_pct"] == 56.25 and curve["spearman"] == -1
    assert curve["trough_um"] == 100 and curve["minimum_pct"] == 25
    assert curve["midpoint_um"] is None and curve["fit_status"] == "fewer_than_six_doses"


def test_no_measured_dose():
    """Keep a trace of a completely missing series."""
    _, _, doses = profiles.summarise(wells=[record(value=None)], policy=Policy())
    (curve,) = profiles.curves(doses=doses)
    assert not curve["doses_valid"] and curve["minimum_pct"] is None


@pytest.mark.regression
def test_known_midpoint():
    """Recover a noiseless synthetic logistic midpoint rather than an absolute 50% crossing."""
    x = np.linspace(-3, 2, 11)
    y = 30 + 80 / (1 + (10**x / 0.25) ** 1.2)
    fit = profiles.fit_curve(x=x, y=y)
    assert fit["midpoint_um"] == pytest.approx(0.25, rel=1e-5)
    assert fit["bottom"] == pytest.approx(30) and fit["top"] == pytest.approx(110)
    assert fit["r_squared"] == pytest.approx(1)
    assert profiles.sigmoid(x=np.array([0.0]), bottom=30, top=110, log_mid=0, hill=1)[0] == 70


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ([95] * 6, "small_or_non_decreasing"),
        ([100, 95, 40, 5, 18, 60], "rebound"),
        ([100, 45, 99, 40, 47, 25], "weak_or_unbracketed"),
        ([500, 450, 390, 360, 320, 305], "fit_failed"),
    ],
)
def test_rejected_fits(values, status):
    """Preserve flat, hook-like, poor or impossible curves without spurious parameters."""
    fit = profiles.fit_curve(x=np.arange(6, dtype=float), y=np.array(values, dtype=float))
    assert fit["fit_status"] == status and all(fit[k] is None for k in profiles.FIT_KEYS)


@pytest.mark.regression
def test_pca_reconstruction():
    """Check scaled scores, singular variance and exact reconstruction in two dimensions."""
    matrix = np.array([[90, 80, 100], [100, 20, 100], [30, 50, 100], [45, 65, 100]])
    data = [
        record(value=float(v), compound=name, dose=i + 1)
        for name, row in zip("ABCD", matrix, strict=True)
        for i, v in enumerate(row)
    ]
    data.append(record(value=100, compound="E"))
    scores, loadings, audit = profiles.pca(doses=data)
    assert audit[0]["excluded"] == "E" and audit[0]["variable_doses"] == 2
    assert audit[0]["pc1_pct"] + audit[0]["pc2_pct"] == pytest.approx(100)
    coordinates = np.array([[r["pc1"], r["pc2"]] for r in scores])
    vectors = np.array([[r["pc1"], r["pc2"]] for r in loadings])
    cols = matrix[:, :2]
    np.testing.assert_allclose(coordinates @ vectors.T, (cols - cols.mean(0)) / cols.std(0, ddof=1))
    np.testing.assert_allclose(coordinates.mean(0), 0, atol=1e-10)


@pytest.mark.parametrize(
    ("matrix", "reason"),
    [
        ([[1, 2], [2, 1]], "need_three_complete_compounds"),
        ([[1, 1], [2, 1], [3, 1]], "need_two_variable_doses"),
        ([[1, 3], [2, 4], [3, 5]], "rank_one"),
    ],
)
def test_pca_rejects_insufficient_data(matrix, reason):
    """Withhold two-dimensional PCA for uninformative datasets."""
    data = [
        record(value=v, compound=str(i), dose=j + 1)
        for i, row in enumerate(matrix)
        for j, v in enumerate(row)
    ]
    scores, loading, audit = profiles.pca(doses=data)
    assert not scores and not loading and audit[0]["status"] == reason
