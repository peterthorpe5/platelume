"""Exercise command options, integrity manifests and reproducible file generation."""

import csv
import json
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from platelume import __version__, cli, pipeline
from platelume.demo import simulate
from platelume.design import study
from platelume.io import digest
from platelume.qc import Policy


def records(*, path: Path) -> list[dict]:
    """Read a generated TSV independently of PlateLume's readers."""
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def test_argv(monkeypatch, capsys):
    """Run the installed module entry point and verify version reporting."""
    monkeypatch.setattr(sys, "argv", ["platelume", "--version"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_module("platelume", run_name="__main__")
    assert stop.value.code == 0 and __version__ in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["plate.xlsx", "--output-dir", "out"])


@pytest.mark.parametrize(
    "args",
    [
        ["--input", "file.tsv", "--top-left-um", "3"],
        ["--demo", "--reference", "test.xlsx"],
        ["--demo", "--layout", "map.tsv"],
        ["--input", "file.tsv", "--layout", "map.tsv", "--dmso-wells", "A1"],
        ["--input", "bad.tsv"],
        ["--manifest", "missing.tsv"],
        ["--demo", "--cv-limit", "0"],
    ],
)
def test_atomic_failure(tmp_path, args):
    """Fail without leaving an output or staging directory."""
    result = cli.main(argv=[*args, "--output-dir", str(tmp_path / "run")])
    assert result == 2 and not list(tmp_path.iterdir())


def test_preserve_results(tmp_path):
    """Reject an existing results directory even if empty."""
    with pytest.raises(ValueError, match="already exists"):
        cli.execute(args=cli.parser().parse_args(["--demo", "--output-dir", str(tmp_path)]))


def test_no_input():
    """Do not emit a successful empty result."""
    with pytest.raises(ValueError, match="No plates"):
        pipeline.analyse(plates=[], policy=Policy(), reference={})


def test_simulate_reproducible(tmp_path):
    """Check the demo generator and pairing manifest without running the pipeline."""
    a = simulate(directory=tmp_path / "first")
    b = simulate(directory=tmp_path / "second")
    assert digest(path=a) == digest(path=b)
    plates = study(files=[], manifest=a)
    assert len(plates) == 8 and len({p.pair for p in plates}) == 4
    assert len({p.group for p in plates}) == 1
    assert all(len(p.layout) == 384 for p in plates)
    for file in a.parent.glob("*.tsv"):
        assert digest(path=file) == digest(path=b.parent / file.name)


def test_save_reference_and_hashes(tmp_path, plate, monkeypatch):
    """Verify a workbook reference is applied and input and output hashes are correct."""
    monkeypatch.setattr(pipeline, "reference_settings", Mock(return_value={"gain": "100"}))
    monkeypatch.chdir(tmp_path)
    plate.read.path.write_text("source")
    ref = tmp_path / "ref.xlsx"
    ref.write_text("reference")
    out = tmp_path / "stage"
    out.mkdir()
    meta = pipeline.save(
        plates=[plate],
        policy=Policy(),
        reference=ref,
        manifest=None,
        output=out,
        demo=False,
        title="Test",
    )
    assert len(meta["inputs"]) == 2 and meta["reference"] == "ref.xlsx"
    rows = records(path=out / "protocols.tsv")
    assert rows[0]["differs"] == "True"
    for entry in records(path=out / "checksums.tsv"):
        assert digest(path=out / entry["file"]) == entry["sha256"]


def test_render_escapes(tmp_path):
    """Avoid terminating the JSON script element with input-controlled labels."""
    file = tmp_path / "test.html"
    label = "</script><script>alert('bad')</script>"
    pipeline.render(tables={"wells": [{"compound": label}]}, metadata={}, path=file)
    html = file.read_text(encoding="utf-8")
    assert label not in html and "\\u003c/script\\u003e" in html
    assert "@@PAYLOAD@@" not in html and "<script src=" not in html


def test_partial_input(tmp_path, simple):
    """Keep unmapped wells and absent addresses with valid local denominators."""
    out = tmp_path / "sparse"
    assert (
        cli.main(argv=["--input", str(simple), "--dmso-wells", "A1:C1", "--output-dir", str(out)])
        == 0
    )
    (qc,) = records(path=out / "plate_qc.tsv")
    assert qc["missing"] == "92" and "Partial map" in qc["warnings"]
    wells = records(path=out / "wells.tsv")
    assert len(wells) == 96 and wells[1]["pct_dmso"] == "75.0" and not wells[2]["pct_dmso"]


@pytest.mark.e2e
@pytest.mark.regression
def test_raw_reader_cli(workbook, tmp_path):
    """Run a separate Python process from Excel file to offline report and TSVs."""
    out = tmp_path / "raw"
    result = subprocess.run(
        [sys.executable, "-m", "platelume", "--input", str(workbook), "--output-dir", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "768 physical wells" in result.stderr
    qc = records(path=out / "plate_qc.tsv")
    assert [q["plate_id"] for q in qc] == ["SYNTH_1", "SYNTH_2"]
    assert [q["median"] for q in qc] == ["10192.5", "20192.5"]
    assert [q["flagged"] for q in qc] == ["0", "8"]
    wells = records(path=out / "wells.tsv")
    assert {r["well"] for r in wells if "near_floor" in r["flags"]} == {
        "A21",
        "A22",
        "A23",
        "A24",
        "B21",
        "B22",
        "B23",
        "B24",
    }
    assert all(not w["pct_dmso"] for w in wells)
    assert not (out / "pca_scores.tsv").exists()
    assert (out / "index.html").is_file() and not list(out.rglob("*.csv"))


@pytest.mark.e2e
def test_quadrants_replay(workbook, tmp_path):
    """Run a synthetic three-dose study and replay the generated study and map files."""
    out = tmp_path / "initial"
    replay = tmp_path / "replay"
    assert (
        cli.main(
            argv=[
                "--input",
                str(workbook),
                "--pattern",
                "blocks",
                "--top-left-um",
                "10",
                "--bottom-left-um",
                "5",
                "--bottom-right-um",
                "2.5",
                "--dmso-wells",
                "A13:H13",
                "--output-dir",
                str(out),
            ]
        )
        == 0
    )
    assert cli.main(argv=["--manifest", str(out / "study.tsv"), "--output-dir", str(replay)]) == 0
    for name in ["plate_qc", "wells", "doses", "curves"]:
        assert (out / f"{name}.tsv").read_bytes() == (replay / f"{name}.tsv").read_bytes()
    assert len(records(path=out / "doses.tsv")) == 576
    assert all(r["fit_status"] == "fewer_than_six_doses" for r in records(path=out / "curves.tsv"))


@pytest.mark.e2e
@pytest.mark.regression
def test_full_demo(tmp_path):
    """Check deterministic expected outputs from the complete paired workflow."""
    out = tmp_path / "demo"
    assert cli.main(argv=["--demo", "--output-dir", str(out)]) == 0
    assert json.loads((out / "run.json").read_text())["synthetic"]
    pairs = records(path=out / "paired.tsv")
    assert len(pairs) == 1408 and any(p["status"] == "low_viability_signal" for p in pairs)
    assert all(p["status"] != "missing_partner" for p in pairs)
    scores = records(path=out / "pca_scores.tsv")
    assert len(scores) == 82 and len(records(path=out / "wells.tsv")) == 3072
    audit = records(path=out / "pca_audit.tsv")
    assert float(audit[0]["pc1_pct"]) == pytest.approx(76.468791526, rel=1e-7)
    assert any(r["fit_status"] == "exploratory" for r in records(path=out / "curves.tsv"))
    assert all(r["units_valid"] == "4" for r in records(path=out / "doses.tsv"))
    assert len(study(files=[], manifest=out / "study.tsv")) == 8
