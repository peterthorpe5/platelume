"""Check plate transfer orientations, study membership and explicit role validation."""

import pytest

from platelume.design import blank_map, identifier, load_map, make_map, region, study


def test_blank_and_range():
    """Never infer controls from geometric position or signal size."""
    assert all(w["role"] == "unassigned" for w in blank_map(size=384).values())
    assert region(spans=["B2:C3", "A1", "A1"], size=96) == {"A1", "B2", "B3", "C2", "C3"}
    with pytest.raises(ValueError, match="Reversed"):
        region(spans=["B2:A1"], size=96)


@pytest.mark.parametrize("bad", ["=2", "+1", "-danger", "@file", "", "name\nother"])
def test_identifier(bad):
    """Reject identifiers which will not survive tabular export."""
    with pytest.raises(ValueError):
        identifier(text=bad)


@pytest.mark.parametrize(
    ("pattern", "control", "a2", "low", "middle"),
    [("blocks", "A13:H13", "A2", "I13", "I1"), ("interleaved", "A2", "A3", "B2", "B1")],
)
def test_transfer(pattern, control, a2, low, middle):
    """Cover source A1, A2 and H12 in both 96-to-384 transfer conventions."""
    data = make_map(size=384, dmso=[control], pattern=pattern, doses=[10, 5, 2.5])
    assert data[control.split(":")[0]]["role"] == "dmso"
    assert data["A1"]["dose_um"] == 10 and data[a2]["source_well"] == "A2"
    assert data[low]["dose_um"] == 2.5 and data[middle]["dose_um"] == 5
    assert data["P24"]["source_well"] == "H12"
    assert not data["A1"]["compound"]
    assert (
        len({(w["source_well"], w["dose_um"]) for w in data.values() if w["role"] == "sample"})
        == 288
    )


@pytest.mark.parametrize(
    ("size", "doses", "dmso"),
    [(96, [1, 2, 3], []), (384, [], []), (384, [1, None, 3], []), (384, [1, 2, 3], ["A1"])],
)
def test_bad_transfer(size, doses, dmso):
    """Reject ambiguous source plates or DMSO collisions."""
    with pytest.raises(ValueError):
        make_map(size=size, dmso=dmso, pattern="blocks", doses=doses)


@pytest.mark.parametrize(
    "row",
    [
        "A1\tunknown\t\t",
        "A1\tsample\tX\t",
        "B1\tcontrol\t\t1",
        "A2\tdmso\t\t1",
        "A2\tblank\t\t-3",
        "A3\tsample\tX\tnan",
        "A2\tcontrol\tC\t0",
        "B2\texclude\t\t\nB02\tblank\t\t",
        "A25\tblank\t\t",
    ],
)
def test_invalid_roles(tmp_path, row):
    """Check unique well identifiers, compound keys and positive concentrations."""
    file = tmp_path / "map.tsv"
    file.write_text("well\trole\tcompound\tdose_um\n" + row + "\n")
    with pytest.raises(ValueError):
        load_map(path=file, size=384)


def test_shared_map(tmp_path, workbook):
    """Allow inspection of draft maps before the analysis gate."""
    file = tmp_path / "map.tsv"
    file.write_text("well\trole\tcompound\tdose_um\nA1\tDMSO\t\t\nB1\tsample\tC001\t0.5\n")
    first, second = study(files=[workbook], layout=file)
    assert first.group != second.group and first.unit != second.unit
    assert first.layout["A1"]["role"] == "dmso"
    assert first.layout["B1"]["compound"] == "C001" and first.layout["B1"]["dose_um"] == 0.5
    assert second.layout["D1"]["role"] == "unassigned"


def test_duplicate(simple):
    """Reject a second reference to the same measurement."""
    with pytest.raises(ValueError, match="Duplicate"):
        study(files=[simple, simple])


@pytest.mark.parametrize(
    "fields",
    ["", "bad\t\t", "Microplate End point\twrong\t", "Microplate End point\thibit\tunmatched"],
)
def test_bad_manifest(tmp_path, workbook, fields):
    """Require one explicit worksheet, a recognised assay and complete matched pairs."""
    file = tmp_path / "study.tsv"
    file.write_text("file\tsheet\tassay\tpair\n" + str(workbook) + "\t" + (fields or "\t\t") + "\n")
    with pytest.raises(ValueError):
        study(files=[], manifest=file)
