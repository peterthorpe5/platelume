"""Multi-plate load tests with realistic well counts and distinct vehicle baselines."""

import json

import pytest

from platelume.cli import main
from platelume.io import addresses, read_tsv, write_tsv


@pytest.mark.e2e
def test_48_plates_from_six_files(tmp_path):
    """Keep all 18,432 readings separate across multiple files with eight acquisitions each."""
    paths = []
    for file_id in range(6):
        records = []
        for index in range(8):
            number = file_id * 8 + index + 1
            for well in addresses(size=384):
                value = number * 100 if well[1:] == "1" else number * (10 + int(well[1:]))
                records.append(dict(plate_id=f"P{number:02}", well=well, raw=value))
        path = tmp_path / f"batch_{file_id}.tsv"
        write_tsv(path=path, rows=records)
        paths.append(str(path))
    layout = tmp_path / "layout.tsv"
    write_tsv(
        path=layout,
        rows=[
            dict(
                well=w,
                role="dmso" if w[1:] == "1" else "sample",
                compound="DMSO" if w[1:] == "1" else "Synthetic A",
                dose_um=0 if w[1:] == "1" else 1,
            )
            for w in addresses(size=384)
        ],
    )
    output = tmp_path / "large"
    assert main(argv=["--input", *paths, "--layout", str(layout), "--output-dir", str(output)]) == 0
    metadata = json.loads((output / "run.json").read_text(encoding="utf-8"))
    assert len(metadata["inputs"]) == 7
    table = output / "wells.tsv"
    with table.open(encoding="utf-8") as stream:
        fields = tuple(stream.readline().strip().split("\t"))
    wells = read_tsv(path=table, required=("well", "pct_dmso"), allowed=fields)
    assert len(wells) == 18432
    assert {float(w["pct_dmso"]) for w in wells if w["well"] == "B2"} == {12}
    assert len({w["plate_id"] for w in wells}) == 48
    assert len((output / "agreement.tsv").read_text().splitlines()) == 1 + 48 * 47 // 2
