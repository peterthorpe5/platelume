"""Shared synthetic reader and design fixtures."""

from pathlib import Path

import pytest

from platelume.design import blank_map
from platelume.io import Plate, Read, addresses


@pytest.fixture
def workbook() -> Path:
    """Return an artificial PHERAstar-shaped two-read workbook, in reverse order."""
    return Path(__file__).parents[1] / "examples" / "synthetic_endpoint.xlsx"


@pytest.fixture
def simple(tmp_path):
    """Return an intentionally sparse input file with 96 physical addresses."""
    file = tmp_path / "read.tsv"
    file.write_text(
        "well\traw\tsize\nA01\t90\t96\nB1\t100\t96\nC1\t110\t96\nA2\t75\t96\n", encoding="utf-8"
    )
    return file


@pytest.fixture
def plate():
    """Build a fully mapped single plate with known negative and low controls."""
    layout = blank_map(size=96)
    values = {}
    for i, well in enumerate(addresses(size=96)):
        layout[well].update(role="sample", compound="X", dose_um=1.0)
        values[well] = (50 + i % 3, well)
    for well, signal in zip(("A1", "B1", "C1"), (99, 100, 101), strict=True):
        layout[well].update(role="dmso", compound="DMSO", dose_um=None)
        values[well] = (signal, well)
    for well, signal in zip(("D1", "E1", "F1"), (9, 10, 11), strict=True):
        layout[well].update(role="positive", compound="Low", dose_um=2.5)
        values[well] = (signal, well)
    raw = Read(
        path=Path("raw.xlsx"),
        sheet="reader",
        identity="ID",
        values=values,
        meta={"test id": "7"},
        protocol={"gain": "3600"},
    )
    return Plate(
        read=raw, plate_id="P1", assay="hibit", group="WT", unit="U1", pair="", layout=layout
    )
