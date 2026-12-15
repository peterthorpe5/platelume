"""Verify plate QC, spatial warnings and DMSO arithmetic independently."""

from dataclasses import replace
from math import log2

import pytest

from platelume.qc import Policy, concordance, correlation, describe, plate_qc, protocol_audit


@pytest.mark.parametrize(
    "settings",
    [
        dict(min_dmso=1),
        dict(z_limit=1.1),
        dict(robust_limit=-1),
        dict(edge_limit=float("nan")),
        dict(low_fraction=1),
    ],
)
def test_policy(settings):
    """Validate thresholds at construction."""
    with pytest.raises(ValueError, match="threshold"):
        Policy(**settings)


def test_describe():
    """Check sample dispersion, absolute deviations and missingness."""
    stats = describe(values=[None, 1, 2, 3])
    assert stats == dict(n=3, mean=2, median=2, sd=1, mad=1, cv_pct=50, minimum=1, maximum=3)
    assert describe(values=[])["median"] is None
    assert describe(values=[0])["cv_pct"] is None


@pytest.mark.regression
def test_normalisation_and_z_prime(plate):
    """Check formulae on a plate with both control groups at known means and SDs."""
    plate.read.values["A2"] = (50, "C16")
    plate.read.values["A3"] = (125, "D16")
    qc, rows, spatial = plate_qc(plate=plate, policy=Policy(), audit=[])
    assert qc["denominator"] == 100 and qc["dmso_cv_pct"] == 1
    assert qc["z_prime"] == pytest.approx(1 - 6 / 90)
    assert rows[1]["pct_dmso"] == 50 and rows[1]["log2_ratio"] == -1
    assert rows[2]["reduction_pct"] == -25 and rows[2]["log2_ratio"] == log2(1.25)
    assert rows[2]["dmso_robust_z"] == pytest.approx(25 / 1.4826)
    assert sum(w["pct_dmso"] for w in rows if w["role"] == "dmso") == 300
    assert len(spatial) == 26
    assert next(r for r in spatial if r["axis"] == "edge" and r["position"])["n"] == 36


def test_missing_zero_exclusion_and_spatial(plate):
    """Never treat missing as measured zero, and preserve explicit exclusions in raw QC."""
    for well in plate.layout:
        if well[0] == "H" or well.endswith("12"):
            plate.read.values[well] = (8, "cell")
    plate.read.values["B2"] = (0, "cell")
    plate.read.values["C2"] = ("OVER", "cell")
    plate.layout["D2"]["role"] = "exclude"
    qc, rows, _ = plate_qc(plate=plate, policy=Policy(edge_limit=0.01), audit=[])
    positions = {w["well"]: w for w in rows}
    assert positions["B2"]["pct_dmso"] == 0 and positions["B2"]["log2_ratio"] is None
    assert positions["C2"]["raw_token"] == "OVER" and positions["C2"]["raw"] is None
    assert positions["D2"]["pct_dmso"] is None and positions["D2"]["raw"] > 0
    assert qc["missing"] == 1 and "Edge and interior" in qc["warnings"]


@pytest.mark.parametrize("vehicle", [(0, 0, 0), (-2, -1, -9), ("NA", "NA", 100), (1, 2, "OVER")])
def test_no_denominator(plate, vehicle):
    """Withhold every ratio and Z prime on inadequate vehicle wells."""
    for well, val in zip(("A1", "B1", "C1"), vehicle, strict=True):
        plate.read.values[well] = (val, well)
    qc, rows, _ = plate_qc(plate=plate, policy=Policy(), audit=[])
    assert qc["status"] == "blocked" and qc["z_prime"] is None
    assert all(r["pct_dmso"] is None for r in rows)


def test_high_control_cv_and_low_z(plate):
    """Retain high-variance controls with an explicit warning, using the arithmetic mean."""
    plate.read.values["A1"] = (400, "A1")
    qc, _, _ = plate_qc(plate=plate, policy=Policy(), audit=[])
    assert qc["denominator"] == pytest.approx(601 / 3)
    assert "High DMSO" in qc["warnings"] and "Low Z" in qc["warnings"]


def test_mixed_positive(plate):
    """Do not pool a control titration as a single Z prime group."""
    plate.layout["D1"]["dose_um"] = 5
    qc, _, _ = plate_qc(plate=plate, policy=Policy(), audit=[])
    assert "Mixed positive" in qc["warnings"] and qc["z_prime"] is None


def test_constant_review(plate):
    """A uniform mapped plate has no measurable robust spread."""
    for well, w in plate.layout.items():
        w["role"] = "dmso" if w["role"] == "dmso" else "sample"
        plate.read.values[well] = (100, well)
    qc, rows, _ = plate_qc(plate=plate, policy=Policy(), audit=[])
    assert qc["status"] == "review" and all(r["raw_robust_z"] is None for r in rows)
    assert "No variation" in qc["warnings"]


def test_protocol_differences(plate):
    """Restrict the external reference to HiBiT and retain recorded settings."""
    alt = replace(plate, plate_id="P2", read=replace(plate.read, protocol={"gain": "3700"}))
    viability = replace(alt, plate_id="V1", assay="viability")
    rows = protocol_audit(plates=[plate, alt, viability], reference={"gain": "3600"})
    assert rows[0]["varies"] and not rows[0]["differs"]
    assert rows[1]["differs"] and rows[1]["recorded"] == "3700"
    assert not rows[2]["differs"] and not rows[2]["varies"]
    qc, _, _ = plate_qc(plate=alt, policy=Policy(), audit=[rows[1]])
    assert "Reference protocol" in qc["warnings"]


def test_correlation_and_matching(plate):
    """Separate positional and treatment comparisons and refuse constant comparisons."""
    assert correlation(left=[1, 1, 1], right=[1, 2, 3]) is None
    assert correlation(left=[1, 2], right=[1, 2]) is None
    assert correlation(left=[90, 75, 70], right=[1, 3, 10], ranks=True) == pytest.approx(-1)
    _, rows, _ = plate_qc(plate=plate, policy=Policy(), audit=[])
    others = [r | {"plate_id": "P2"} for r in rows]
    comparisons = concordance(wells=rows + others)
    assert comparisons[0]["n"] == 96 and comparisons[0]["pearson"] == pytest.approx(1)
    assert comparisons[1]["n"] == 1 and comparisons[1]["spearman"] is None
    assert concordance(wells=rows + others[:-1])[0]["match"] == "treatment"
    assert not concordance(wells=rows + [r | {"compound": "Y"} for r in others[:-1]])
