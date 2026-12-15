"""Check input precision, error handling, workbook shape and table integrity."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from platelume import io


@pytest.mark.parametrize(
    ("value", "number", "status"),
    [
        (None, None, "missing"),
        (" ", None, "missing"),
        ("N/A", None, "missing"),
        ("-", None, "missing"),
        ("OVRFLW", None, "overflow"),
        (">100", None, "overflow"),
        ("OVER", None, "overflow"),
        ("=4+3", None, "formula"),
        ("1,000", None, "invalid"),
        ("inf", None, "invalid"),
        (True, None, "invalid"),
        ("1e55", None, "invalid"),
        ("1e-45", None, "invalid"),
        ("1_000", None, "invalid"),
        (" 2.75e2 ", 275, ""),
        (0, 0, "nonpositive"),
        (-12, -12, "nonpositive"),
    ],
)
def test_numeric(value, number, status):
    """Distinguish measured zero from missing, overflow, formulae and invalid text."""
    assert io.numeric(value=value) == (number, status)


@pytest.mark.parametrize(("size", "last"), [(96, "H12"), (384, "P24")])
def test_addresses(size, last):
    """Ensure a bijection between the rectangular grid and canonical addresses."""
    names = io.addresses(size=size)
    assert names[0] == "A1" and names[-1] == last and len(set(names)) == size
    assert io.canonical(name=" b02 ", size=size) == "B2"


@pytest.mark.parametrize("name", ["H13", "I1", "X4", "A0", "12A", "A-1", "AA1", "A001"])
def test_invalid_address(name):
    """Reject addresses outside the physical 96-well plate."""
    with pytest.raises(ValueError, match="Invalid well"):
        io.canonical(name=name, size=96)


@pytest.mark.parametrize(
    "text",
    [
        "well\traw\traw\nA1\t2\t4",
        "well\traw\n",
        "well\twrong\nA1\t1",
        "well\traw\nA1",
        "well\traw\nA1\t2\t4",
        "well\traw\nA1\t2\x07x",
        "well\traw\tsize\nA1\t12\t96\nA01\t1\t96",
        "well\traw\tsize\nA1\t3\t96\nB2\t5\t384",
        "well\traw\nA1\t2",
        "well\traw\tsize\nA1\t0\t1536",
    ],
)
def test_invalid_tsv(tmp_path, text):
    """Reject malformed tables, ambiguous dimensions and duplicate wells."""
    path = tmp_path / "bad.tsv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        io.read_file(path=path)


def test_long_format(simple):
    """Preserve the original data line and materialise unmeasured positions."""
    (read,) = io.read_file(path=simple)
    assert read.values["A1"] == ("90", "line 2")
    assert read.values["A3"] == (None, "")
    assert read.identity == "read" and len(read.values) == 96


def test_tsv_safety(tmp_path):
    """Keep numbers numeric and neutralise text that spreadsheet software might evaluate."""
    path = tmp_path / "safe.tsv"
    io.write_tsv(path=path, rows=[dict(text="=SUM(A1)", value=-3, missing=None)])
    assert path.read_text() == "text\tvalue\tmissing\n'=SUM(A1)\t-3\t\n"
    assert len(io.digest(path=path)) == 64


@pytest.mark.regression
def test_workbook_protocol_identity(workbook):
    """Use the test identifier, including when sheet suffixes refer to a different read."""
    second, first = io.read_file(path=workbook)
    assert second.identity == "SYNTH_2" and first.identity == "SYNTH_1"
    assert second.protocol["focal height [mm]"] == "15"
    assert first.protocol["focal height [mm]"] == "14"
    assert second.values["A21"] == (110, "V16")
    assert first.values["P24"] == (10384, "Y31")
    assert len(second.values) == 384
    with pytest.raises(ValueError, match="consistent protocol"):
        io.reference_settings(path=workbook)


def test_grid_offset_and_raw_label():
    """Select the labelled raw grid over numeric derived tables."""
    header = (None, None, *range(1, 13), None)
    body = [(None, r, *range(12), None) for r in "ABCDEFGH"]
    rows = [(None, "Raw Data (test)"), header, *body, header, *body]
    assert io.grid(rows=rows, title="Raw")["B2"] == (1, "D4")
    assert io.grid(rows=[("Notes",)], title="Notes") == {}


@pytest.mark.parametrize("case", ["short", "columns", "row", "double", "absent"])
def test_broken_grid(case):
    """Fail closed for an absent, incomplete or ambiguous endpoint."""
    header = (None, *range(1, 13))
    body = [(r, *range(12)) for r in "ABCDEFGH"]
    variants = {
        "short": [header, *body[:6]],
        "columns": [header[:-1], *body],
        "row": [header, body[0], body[0], *body[2:]],
        "double": [header, *body, header, *body],
        "absent": [("hello",)],
    }
    with pytest.raises(ValueError):
        io.grid(rows=variants[case], title="End Point")


def test_reference_and_private_fields(monkeypatch, tmp_path):
    """Exclude instrument usernames and paths while retaining configured protocol settings."""
    rows = [
        ("User: ignored",),
        ("Path: nowhere",),
        ("Gain:", 3600),
        ("Test ID:", 14),
        ("Other:",),
        ("Emission:", None),
    ]
    meta, protocol = io.metadata(rows=rows)
    assert meta == {"test id": "14"} and protocol == {"gain": "3600", "emission": ""}
    monkeypatch.setattr(io, "sheet_records", Mock(return_value={"Reference": rows}))
    assert io.reference_settings(path=tmp_path / "ref.xlsx") == protocol
    with pytest.raises(ValueError, match="No endpoint"):
        io.read_file(path=tmp_path / "ref.xlsx")


def test_sheets_rejected(tmp_path):
    """Report unsupported suffixes and damaged Excel archives."""
    with pytest.raises(ValueError, match="Expected .xlsx"):
        io.read_file(path=tmp_path / "plate.xls")
    corrupt = tmp_path / "bad.xlsx"
    corrupt.write_text("invalid")
    with pytest.raises(ValueError, match="Unreadable"):
        io.read_file(path=corrupt)


@pytest.mark.parametrize(("width", "row"), [(257, ()), (2, (None,) * 257)])
def test_sheet_limits(monkeypatch, tmp_path, width, row):
    """Limit pathological worksheet dimensions even with incorrect XML metadata."""
    worksheet = SimpleNamespace(max_row=1, max_column=width, values=[row], title="huge")
    book = SimpleNamespace(worksheets=[worksheet], close=Mock())
    monkeypatch.setattr(io, "load_workbook", Mock(return_value=book))
    with pytest.raises(ValueError, match="limits"):
        io.sheet_records(path=tmp_path / "weird.xlsx")
    book.close.assert_called_once()


def test_extra_map_and_mismatch(monkeypatch, workbook):
    """Ignore a layout grid when labelled measurements exist and catch conflicting settings."""
    sheets = io.sheet_records(path=workbook)
    sheets["Layout"] = sheets["Microplate End point"][14:]
    monkeypatch.setattr(io, "sheet_records", Mock(return_value=sheets))
    assert len(io.excel_reads(path=workbook)) == 2
    sheets["End point_3"] = [("broken",)]
    with pytest.raises(ValueError, match="Missing raw"):
        io.excel_reads(path=workbook)
    del sheets["End point_3"]
    sheets["Protocol Information_1"].append(("Microplate name:", "GREINER 96"))
    with pytest.raises(ValueError, match="disagrees"):
        io.excel_reads(path=workbook)
    sheets["Protocol Information_3"] = [("Test ID: 1",), ("Gain:", 60)]
    with pytest.raises(ValueError, match="Contradictory"):
        io.excel_reads(path=workbook)
