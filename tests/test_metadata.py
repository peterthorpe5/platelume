"""Check study metadata in spreadsheets, TSV imports and flexible repeat designs."""

from unittest.mock import Mock

import pytest

from platelume import io
from platelume.design import load_map, study
from platelume.pipeline import analyse
from platelume.qc import Policy


@pytest.mark.regression
def test_same_book_metadata(workbook):
    """Reconcile a complete two-acquisition synthetic example."""
    source = workbook.with_name("synthetic_metadata.xlsx")
    plates = study(files=[], manifest=source)
    assert len(plates) == 2 and plates[0].group == plates[1].group == "Example"
    assert plates[0].unit == "U1" and plates[1].unit == "U2"
    assert plates[0].layout["I13"]["source_well"] == "A1"
    assert plates[0].layout["P24"]["dose_um"] == 2.5
    analysis = analyse(plates=plates, policy=Policy(), reference={})
    assert [q["dmso_mean"] for q in analysis["plate_qc"]] == [10097, 20097]
    assert all(r["units_valid"] == 2 for r in analysis["doses"])
    assert len(analysis["doses"]) == 292


@pytest.mark.parametrize(
    "rows",
    [
        [("role",)],
        [("well", "role", "role")],
        [("well", "role", "typo")],
        [("well", "role"), ("A1", "=A2")],
        [("well", "role"), (None, None)],
        [(None, "well", "role"), ("extra", "A1", "dmso")],
    ],
)
def test_invalid_metadata_headers(monkeypatch, tmp_path, rows):
    """Refuse formulae, extra data and fields that would be ignored."""
    monkeypatch.setattr(io, "sheet_records", Mock(return_value={"Layout": rows}))
    with pytest.raises(ValueError):
        load_map(path=tmp_path / "metadata.xlsx", size=96)


def test_metadata_paths(workbook, tmp_path):
    """Handle missing map worksheets and unsupported metadata extensions."""
    with pytest.raises(ValueError, match="Missing metadata"):
        load_map(path=workbook, size=384)
    with pytest.raises(ValueError, match="metadata"):
        load_map(path=tmp_path / "bad.xml", size=384)
    file = tmp_path / "map.tsv"
    file.write_text("well\trole\tcompound\nA1\tunassigned\tX\n")
    with pytest.raises(ValueError, match="Choose a role"):
        load_map(path=file, size=96)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("time_h", "-1"),
        ("time_h", "NaN"),
        ("repeat_type", "maybe"),
        ("repeat_type", "technical"),
        ("map_sheet", "Layout"),
    ],
)
def test_bad_repeat_metadata(simple, tmp_path, key, value):
    """Require explicit design parameters with recognised units and repeat types."""
    file = tmp_path / "design.tsv"
    file.write_text(f"file\t{key}\n{simple.name}\t{value}\n")
    with pytest.raises(ValueError):
        study(files=[], manifest=file)


@pytest.mark.parametrize(("first", "second"), [("control\t1", "KO\t1"), ("KO\t1", "KO\t2")])
def test_group_guard(workbook, tmp_path, first, second):
    """Keep distinct conditions separate even if assigned an identical group label."""
    path = tmp_path / "design.tsv"
    path.write_text(
        "file\tsheet\tgroup\tcell_line\ttime_h\n"
        + f"{workbook}\tMicroplate End point\tG\t{first}\n"
        + f"{workbook}\tMicroplate End point_1\tG\t{second}\n"
    )
    with pytest.raises(ValueError, match="consistent cell_line"):
        study(files=[], manifest=path)


def test_unknown_stays_separate(simple, tmp_path):
    """An unknown repeat type cannot be pooled accidentally."""
    path = tmp_path / "design.tsv"
    path.write_text(f"file\tgroup\trepeat_type\n{simple.name}\tG\tunknown\n")
    with pytest.raises(ValueError, match="Leave group"):
        study(files=[], manifest=path)
    path.write_text(f"file\tgroup\trepeat_type\n{simple.name}\t\tunknown\n")
    assert study(files=[], manifest=path)[0].group == "read"


def test_unmapped_and_different_assays(plate):
    """Record the missing reference and do not calculate cross-assay correlations."""
    from dataclasses import replace

    for item in plate.layout.values():
        item.update(role="sample", compound="x", dose_um=1.2)
    result = analyse(
        plates=[plate, replace(plate, plate_id="viab", assay="viability")],
        reference={},
        policy=Policy(),
    )
    assert not result["agreement"]
    assert result["plate_qc"][0]["status"] == "raw only"
    assert result["pca_audit"][0]["excluded"] == "x"
