"""Regression tests for fail-closed metadata, replicate defaults and the portable build."""

import json
import runpy
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from platelume import pipeline
from platelume.cli import main, parser
from platelume.design import infer_repeats, load_map, make_map, study, validate_plate
from platelume.io import addresses, write_tsv
from platelume.qc import Policy, plate_qc


@pytest.mark.parametrize("role", ["sample", "positive", "control"])
@pytest.mark.parametrize("dose", ["", "0", "-2", "NaN", "inf", "1_0", "2 µM", "1e13"])
def test_dose_required(tmp_path, role, dose):
    """Demand a positive finite concentration on every treated well."""
    layout = tmp_path / "layout.tsv"
    layout.write_text(f"well\trole\tcompound\tdose_um\nA1\t{role}\tX\t{dose}\n")
    with pytest.raises(ValueError, match="A1"):
        load_map(path=layout, size=96)


@pytest.mark.parametrize(
    ("role", "name", "dose"),
    [
        ("sample", "", 10),
        ("sample", "TBC", 10),
        ("control", "unknown", 1),
        ("positive", "?", 1),
        ("dmso", "Compound Y", 0),
        ("blank", "DMSO", 0),
        ("control", "dmso", 1),
        ("bad", "X", 0),
    ],
)
def test_correct_labels_even_in_python_api(plate, role, name, dose):
    """Require unequivocal treatment names and DMSO identifiers."""
    plate.layout["B2"].update(role=role, compound=name, source_well="G1", dose_um=dose)
    with pytest.raises(ValueError, match="B2"):
        validate_plate(plate=plate, min_dmso=3)


def test_incomplete_address_set(plate):
    """Reject invalid in-memory layouts before joining to a plate."""
    plate.layout["A1"]["well"] = "A2"
    with pytest.raises(ValueError, match="mismatched"):
        validate_plate(plate=plate, min_dmso=3)
    del plate.layout["A1"]
    with pytest.raises(ValueError, match="complete map"):
        validate_plate(plate=plate, min_dmso=3)


def test_invalid_second_plate_blocks_entire_study(plate, monkeypatch):
    """No normalisation or diagnostic calculations may run before all designs pass."""
    invalid = replace(plate, plate_id="bad", layout=make_map(size=96, dmso=[]))
    audit = Mock()
    monkeypatch.setattr(pipeline, "protocol_audit", audit)
    with pytest.raises(ValueError, match="bad needs explicit role=dmso"):
        pipeline.analyse(plates=[plate, invalid], policy=Policy(), reference={})
    audit.assert_not_called()


def test_retired_shortcuts():
    """Explicit DMSO flags must not bypass a physical map."""
    for flag in ("--dmso-wells", "--pattern", "--top-left-um"):
        with pytest.raises(SystemExit):
            parser().parse_args(["--input", "raw", "--output-dir", "out", flag, "x"])


def test_randomised_and_invalid_well(plate):
    """Record confirmed lack of randomisation and missing reference readings."""
    plate.layout["A2"].update(role="dmso", compound="", dose_um=0)
    plate.read.values["A2"] = ("NA", "cell")
    plate.read.values["D1"] = (700, "cell")
    q, _, _ = plate_qc(plate=replace(plate, randomised="no"), policy=Policy(), audit=[])
    assert "Non-randomised" in q["warnings"] and "invalid or non-positive" in q["warnings"]
    assert q["denominator"] == 100 and "Check positive controls" in q["warnings"]


def test_invalid_randomisation(simple, tmp_path):
    """Reject ambiguous confirmation of the plate ordering."""
    path = tmp_path / "study.tsv"
    path.write_text(f"file\trandomised\n{simple.name}\tprobably\n")
    with pytest.raises(ValueError, match="randomised"):
        study(files=[], manifest=path)


def test_pair_replay(workbook, tmp_path, caplog):
    """Persist a tentative pair through CLI results, QC, logging and study replay."""
    manifest = tmp_path / "inputs.tsv"
    rows = [
        dict(
            file=str(workbook),
            sheet=sheet,
            plate_id=f"KO_n{i}_20261120",
            repeat_type="unknown",
            layout=str(workbook.with_name("layout.tsv")),
        )
        for i, sheet in enumerate(("Microplate End point", "Microplate End point_1"), 1)
    ]
    write_tsv(path=manifest, rows=rows)
    output = tmp_path / "run"
    caplog.set_level("INFO")
    assert main(argv=["--manifest", str(manifest), "--output-dir", str(output)]) == 0
    assert "assumed biological" in caplog.text
    design = json.loads((output / "run.json").read_text())["design"]
    assert {p["repeat_type"] for p in design} == {"assumed_biological"}
    assert len({p["group"] for p in design}) == 1 and len({p["unit"] for p in design}) == 2
    assert all(p["randomised"] == "unknown" for p in design)
    replay = study(files=[], manifest=output / "study.tsv")
    assert all(p.repeat_type == "assumed_biological" for p in replay)
    tables = pipeline.analyse(plates=replay, policy=Policy(), reference={})
    assert all(d["units_valid"] == 2 for d in tables["doses"])
    assert "Assumed non-randomised" in (output / "plate_qc.tsv").read_text()
    for row in rows:
        row.update(group="KO", unit="U1", repeat_type="technical", randomised="yes")
    write_tsv(path=manifest, rows=rows)
    explicit = study(files=[], manifest=manifest)
    tables = pipeline.analyse(plates=explicit, policy=Policy(), reference={})
    assert all(d["units_valid"] == 1 for d in tables["doses"])
    assert all("assumed" not in p["warnings"].lower() for p in tables["plate_qc"])


@pytest.mark.parametrize(
    ("first", "second", "match"),
    [
        ("n1", "n2", True),
        ("N1", "N2", True),
        ("test-n1", "test-n2", True),
        ("n1", "n20", False),
        ("KO_n1", "WT_n2", False),
        ("sampleN1", "sampleN2", False),
        ("n1_n1", "n2_n1", False),
        ("n1", "n1", False),
    ],
)
def test_reader_matching(plate, first, second, match):
    """Only isolated and unique reader labels may supply provisional biological units."""
    plates = [
        replace(plate, plate_id=k, unit=k, group=k, read=replace(plate.read, identity=v))
        for k, v in [("P1", first), ("P2", second)]
    ]
    result = infer_repeats(plates=plates)
    assert (result[0].group == result[1].group) == match
    for field in (
        {"time_h": 2},
        {"cell_line": "Other"},
        {"batch": "A"},
        {"assay": "viability"},
        {"repeat_type": "single"},
        {"unit": "Fixed"},
    ):
        changed = infer_repeats(plates=[plates[0], replace(plates[1], **field)])
        assert changed[0].group != changed[1].group


def test_zero_control_run(tmp_path):
    """An otherwise complete map without DMSO cannot yield any files."""
    positions = addresses(size=96)
    raw = tmp_path / "data.tsv"
    layout = tmp_path / "map.tsv"
    write_tsv(path=raw, rows=[dict(well=w, raw=4) for w in positions])
    write_tsv(path=layout, rows=[dict(well=w, role="blank") for w in positions])
    out = tmp_path / "results"
    assert main(argv=["--input", str(raw), "--layout", str(layout), "--output-dir", str(out)]) == 2
    assert not out.exists() and not list(tmp_path.glob(".platelume-*"))


def test_app_build(workbook, tmp_path, monkeypatch):
    """Build the portable app from packaged assets and reject accidental overwrites."""
    from platelume.web import build_html

    target = tmp_path / "app.html"
    monkeypatch.setattr(
        sys,
        "argv",
        ["platelume.web", "--examples-dir", str(workbook.parent), "--output", str(target)],
    )
    monkeypatch.delitem(sys.modules, "platelume.web", raising=False)
    runpy.run_module("platelume.web", run_name="__main__")
    html = Path(target).read_text(encoding="utf-8")
    assert html == build_html(examples=workbook.parent)
    assert "<script src" not in html and "synthetic_metadata.xlsx" in html
    assert "@@CONFIG@@" not in html and "CRBN_KO" not in html
    with pytest.raises(FileExistsError):
        runpy.run_module("platelume.web", run_name="__main__")


def test_missing_treatment_and_excluded_well(plate):
    """Separate missing measurements from valid assignments during profiling."""
    plate.layout["B2"].update(compound="Missing")
    plate.read.values["B2"] = ("ND", "B2")
    plate.layout["C2"].update(role="exclude")
    tables = pipeline.analyse(plates=[plate], policy=Policy(), reference={})
    assert tables["pca_audit"][0]["excluded"] == "Missing"
    assert tables["curves"][0]["doses_valid"] == 0


def test_missing_protocol_warning(plate):
    """A missing embedded protocol is recorded as a QC warning after design validation."""
    p = replace(plate, read=replace(plate.read, protocol={}))
    qc, _, _ = plate_qc(plate=p, policy=Policy(), audit=[])
    assert "No embedded protocol" in qc["warnings"]
