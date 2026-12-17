"""Run the analysis, record provenance and render a self-contained offline report."""

from __future__ import annotations

import json
import logging
import os
import platform
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from . import __version__
from .design import validate_plate
from .io import DESCRIPTORS, Plate, digest, reference_settings, write_tsv
from .profiles import curves, pca, summarise
from .qc import Policy, concordance, plate_qc, protocol_audit

LOG = logging.getLogger(__name__)
ASSETS = Path(__file__).with_name("assets")


def analyse(*, plates: list[Plate], policy: Policy, reference: dict) -> dict:
    """Calculate all result tables using only the supplied acquisitions and settings."""
    if not plates:
        raise ValueError("No plates to analyse")
    for plate in plates:
        validate_plate(plate=plate, min_dmso=policy.min_dmso)
    audit = protocol_audit(plates=plates, reference=reference)
    summaries, wells, positions = [], [], []
    for plate in plates:
        current = [a for a in audit if a["plate_id"] == plate.plate_id]
        qc, rows, spatial = plate_qc(plate=plate, policy=policy, audit=current)
        summaries.append(qc)
        wells.extend(rows)
        positions.extend(spatial)
    pairs, units, doses = summarise(wells=wells, policy=policy)
    scores, loadings, pca_info = pca(doses=doses)
    return dict(
        plate_qc=summaries,
        wells=wells,
        spatial=positions,
        protocols=audit,
        agreement=concordance(wells=wells),
        paired=pairs,
        units=units,
        doses=doses,
        curves=curves(doses=doses),
        pca_scores=scores,
        pca_loadings=loadings,
        pca_audit=pca_info,
    )


def report_template() -> str:
    """Return the offline report shared by the browser and command-line applications."""
    template = (ASSETS / "report.html").read_text(encoding="utf-8")
    css = (ASSETS / "report.css").read_text(encoding="utf-8")
    js = (ASSETS / "report.js").read_text(encoding="utf-8")
    return template.replace("@@CSS@@", css).replace("@@JS@@", js)


def render(*, tables: dict, metadata: dict, path: Path) -> None:
    """Embed JSON safely, including user labels containing HTML."""
    data = (
        json.dumps(
            dict(**tables, run=metadata), allow_nan=False, ensure_ascii=True, separators=(",", ":")
        )
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
    )
    path.write_text(
        report_template().replace("@@PAYLOAD@@", data),
        encoding="utf-8",
    )


def save(
    *,
    plates: list[Plate],
    policy: Policy,
    reference: Path | None,
    manifest: Path | None,
    output: Path,
    demo: bool,
    title: str,
) -> dict:
    """Save analysis tables, reusable maps, audit information, report and output checksums.

    Args:
        plates: Validated acquisitions.
        policy: Thresholds applied during review.
        reference: Optional independent HiBiT protocol.
        manifest: Source study table if used.
        output: Empty staging area, possibly containing synthetic inputs.
        demo: Label the output as a simulation.
        title: Human-readable study title.

    Returns:
        Compact run metadata suitable for logging and validation.
    """
    settings = reference_settings(path=reference) if reference else {}
    tables = analyse(plates=plates, policy=policy, reference=settings)
    paths = {p.read.path for p in plates} | {
        Path(p.layout_source) for p in plates if p.layout_source
    }
    paths.update(p for p in (manifest, reference) if p)
    inputs = [
        dict(file=p.name, sha256=digest(path=p)) for p in sorted({p.resolve() for p in paths})
    ]
    metadata = dict(
        title=title,
        version=__version__,
        synthetic=demo,
        design=[
            dict(
                plate_id=p.plate_id,
                repeat_type=p.repeat_type,
                group=p.group,
                unit=p.unit,
                randomised=p.randomised,
            )
            for p in plates
        ],
        policy=asdict(policy),
        generated_utc=datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        python=platform.python_version(),
        packages={p: version(p) for p in ("numpy", "scipy", "openpyxl", "defusedxml")},
        inputs=inputs,
        reference=reference.name if reference else "",
        tables=[k for k, v in tables.items() if v],
    )
    for name, records in tables.items():
        if records:
            write_tsv(path=output / f"{name}.tsv", rows=records)
    (output / "maps").mkdir()
    inventory = []
    for i, plate in enumerate(plates, 1):
        name = f"maps/plate_{i:04d}.tsv"
        write_tsv(path=output / name, rows=list(plate.layout.values()))
        inventory.append(
            dict(
                file=os.path.relpath(plate.read.path, output),
                sheet=plate.read.sheet,
                plate_id=plate.plate_id,
                assay=plate.assay,
                group=plate.group if plate.repeat_type != "unknown" else "",
                unit=plate.unit if plate.repeat_type != "unknown" else "",
                pair=plate.pair,
                layout=name,
                **{k: getattr(plate, k) for k in DESCRIPTORS},
            )
        )
    write_tsv(path=output / "study.tsv", rows=inventory)
    (output / "run.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    render(tables=tables, metadata=metadata, path=output / "index.html")
    write_tsv(
        path=output / "checksums.tsv",
        rows=[
            dict(file=str(p.relative_to(output)), sha256=digest(path=p))
            for p in sorted(output.rglob("*"))
            if p.is_file()
        ],
    )
    LOG.info("Completed %d plates and %d physical wells", len(plates), len(tables["wells"]))
    return metadata
