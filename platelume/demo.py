"""Reproducible paired artificial assays for installation and integration checks."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .io import addresses, write_tsv


def simulate(*, directory: Path, seed: int = 42) -> Path:
    """Create four paired synthetic experiments, with different well order between assays.

    Args:
        directory: New directory to create.
        seed: Reproducibility seed for well permutation and signal noise.

    Returns:
        Path to a self-contained example manifest with synthetic input tables.
    """
    directory.mkdir(parents=True)
    rng = np.random.default_rng(seed)
    positions = addresses(size=384)
    design = [("dmso", "DMSO", None)] * 16 + [("positive", "Low reference", 1.0)] * 8
    design += [("blank", "", None)] * 8
    levels = [0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0]
    design += [
        ("sample" if i <= 41 else "control", f"Demo-{i:02}", dose)
        for i in range(1, 45)
        for dose in levels
    ]
    manifest = []
    for unit in range(1, 5):
        for assay in ("hibit", "viability"):
            plate_id = f"Demo_{unit}_{assay}"
            raw, layout = [], []
            baseline = rng.uniform(40000, 65000)
            for well, index in zip(positions, rng.permutation(len(design)), strict=True):
                role, compound, dose = design[index]
                fraction = {"dmso": 1.0, "positive": 0.12, "blank": 0.006}.get(role)
                if fraction is None:
                    i = int(compound[-2:])
                    mid = 0.04 * 1.54 ** (i % 14)
                    effect = 0.02 if i % 6 == 0 else 0.56 + 0.08 * (i % 5)
                    fraction = 1 - effect / (1 + (mid / dose) ** 1.3)
                    if i % 9 == 0:
                        fraction += 0.38 * dose / (dose + 5)
                    if assay == "viability":
                        fraction = 1 - (0.65 if i % 5 == 0 else 0.08) * dose / (dose + 2)
                signal = round(baseline * fraction * rng.normal(1, 0.025))
                raw.append(dict(well=well, raw=signal, size=384))
                layout.append(dict(well=well, role=role, compound=compound, dose_um=dose))
            write_tsv(path=directory / f"{plate_id}.tsv", rows=raw)
            write_tsv(path=directory / f"{plate_id}_layout.tsv", rows=layout)
            manifest.append(
                dict(
                    file=f"{plate_id}.tsv",
                    sheet="",
                    plate_id=plate_id,
                    assay=assay,
                    group="Synthetic series",
                    randomised="yes",
                    repeat_type="biological",
                    unit=f"Unit {unit}",
                    pair=f"Pair {unit}",
                    layout=f"{plate_id}_layout.tsv",
                )
            )
    path = directory / "study.tsv"
    write_tsv(path=path, rows=manifest)
    return path
