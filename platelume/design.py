"""Construct explicit study designs, including 96-to-384 source plate mappings."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from string import ascii_uppercase

from .io import (
    FIELDS,
    MAP_FIELDS,
    ROLES,
    Plate,
    addresses,
    canonical,
    digest,
    metadata_table,
    numeric,
    read_file,
)


def identifier(*, text: str) -> str:
    """Ensure a required key is printable and round-trips through a spreadsheet safely."""
    if not text.strip() or text[0] in "=+-@" or not text.isprintable():
        raise ValueError(
            f"Invalid identifier {text!r}. Use a printable name starting with a letter or digit."
        )
    return text


def blank_map(*, size: int) -> dict:
    """Create a complete map in which every well has an explicit unknown role."""
    return {
        w: dict(
            well=w,
            role="unassigned",
            compound="",
            dose_um=None,
            source_plate="",
            source_well="",
            well_note="",
        )
        for w in addresses(size=size)
    }


TREATED = {"sample", "control", "positive"}
PLACEHOLDERS = {"?", "-", "unknown", "tbc", "tbd", "na", "n/a", "nan", "none", "unassigned"}
REPLICATE = re.compile(r"(?<![a-zA-Z0-9])n([12])(?![a-zA-Z0-9])", re.I)


def check_well(*, well: str, role: str, compound: str, dose: float | None) -> None:
    """Validate one annotation without inferring chemistry from a coordinate or its signal."""
    if role not in ROLES:
        raise ValueError(f"{well} has an unknown role {role!r}")
    if dose is not None and (not math.isfinite(dose) or not 0 <= dose <= 1e12):
        raise ValueError(f"Invalid concentration at {well}. Use a finite dose_um in µM.")
    if compound:
        identifier(text=compound)
    name = compound.strip().lower()
    if role in TREATED:
        if not name or name in PLACEHOLDERS:
            raise ValueError(f"{well} needs a compound ID in the metadata")
        if not dose:
            raise ValueError(f"{well} needs a positive dose_um in µM")
    if (role == "dmso" and name not in {"", "dmso"}) or (
        name == "dmso" and role not in {"dmso", "exclude"}
    ):
        raise ValueError(
            f"{well} has conflicting DMSO and compound labels. Check role and compound."
        )
    if role in {"dmso", "blank", "unassigned"} and dose:
        raise ValueError(f"{well} cannot have a non-zero concentration")
    if role == "unassigned" and compound:
        raise ValueError(f"Choose a role for compound {compound} in {well}")


def validate_plate(*, plate: Plate, min_dmso: int) -> None:
    """Block incomplete designs and unusable DMSO references before any study calculations."""
    label = plate.plate_id
    expected = set(addresses(size=len(plate.read.values)))
    if set(plate.layout) != expected or set(plate.read.values) != expected:
        raise ValueError(f"{label} needs a complete map matching its physical plate")
    missing, controls = [], []
    for well, row in plate.layout.items():
        if row.get("well") != well:
            raise ValueError(f"{label} has a mismatched map at {well}")
        role = row.get("role", "")
        check_well(
            well=f"{label} {well}",
            role=role,
            compound=row.get("compound", ""),
            dose=row.get("dose_um"),
        )
        if role == "unassigned":
            missing.append(well)
        if role == "dmso":
            signal, _ = numeric(value=plate.read.values[well][0])
            if signal is not None:
                controls.append(signal)
    if len(controls) < min_dmso or math.fsum(controls) <= 0:
        raise ValueError(
            f"{label} needs explicit role=dmso wells with at least {min_dmso} numeric readings "
            f"and a positive mean. Found {len(controls)} usable DMSO readings. "
            f"{len(missing)} unassigned wells. Check the map."
        )
    if missing:
        raise ValueError(
            f"{label} has {len(missing)} unassigned wells including {', '.join(missing[:5])}. "
            "Complete every role, including blank or exclude where appropriate."
        )


def infer_repeats(*, plates: list[Plate]) -> list[Plate]:
    """Mark a unique, otherwise undeclared n1 and n2 pair as assumed biological units.

    Args:
        plates: Acquisitions with explicit group or unit fields already resolved.

    Returns:
        A copy with only the matching pairs changed. Explicit assignments always take precedence.
    """
    candidates = defaultdict(list)
    result = plates.copy()
    for i, plate in enumerate(plates):
        if (
            plate.repeat_type not in {"", "unknown"}
            or plate.group != plate.plate_id
            or (plate.unit != plate.plate_id)
        ):
            continue
        for label in (plate.plate_id, plate.read.identity):
            matches = list(REPLICATE.finditer(label))
            if matches:
                if len(matches) == 1:
                    title = "Assumed / " + REPLICATE.sub("n1+n2", label)
                    key = (title, plate.assay, plate.cell_line, plate.time_h, plate.batch)
                    candidates[key].append((i, matches[0][1]))
                break
    occupied = {p.group for p in plates}
    for key, rows in candidates.items():
        title = key[0]
        if len(rows) == 2 and {n for _, n in rows} == {"1", "2"} and title not in occupied:
            for i, _ in rows:
                result[i] = replace(plates[i], group=title, repeat_type="assumed_biological")
            occupied.add(title)
    return result


def load_map(*, path: Path, size: int, sheet: str = "Layout", cache: dict | None = None) -> dict:
    """Validate unique positions, control roles and concentrations on a sparse or complete map.

    Args:
        path: Layout TSV or Excel workbook. Lowercase or padded well names are accepted.
        size: Size of the actual reader matrix.
        sheet: Explicit Excel worksheet containing this layout.
        cache: Per-study workbook cache.

    Returns:
        One annotation per physical well, preserving unmapped positions as unassigned.
    """
    result = blank_map(size=size)
    seen = set()
    for row in metadata_table(
        path=path, sheet=sheet, required=("well", "role"), allowed=MAP_FIELDS, cache=cache
    ):
        well = canonical(name=row["well"], size=size)
        role = row["role"].lower()
        if well in seen or role not in ROLES:
            raise ValueError(
                f"Repeated well or unknown role at {well} in {path.name}, sheet {sheet}"
            )
        seen.add(well)
        compound = row.get("compound", "")
        try:
            token = row.get("dose_um", "")
            if "_" in token:
                raise ValueError
            dose = float(token) if token else None
        except ValueError as exc:
            raise ValueError(f"{sheet} {well} needs a numeric dose_um in µM") from exc
        check_well(well=f"{sheet} {well}", role=role, compound=compound, dose=dose)
        result[well].update(
            role=role,
            compound=compound,
            dose_um=dose,
            source_plate=row.get("source_plate", ""),
            source_well=row.get("source_well", ""),
            well_note=row.get("well_note", ""),
        )
    return result


def region(*, spans: list[str], size: int) -> set[str]:
    """Expand named wells and inclusive rectangles, rejecting reversed endpoints."""
    wells = set()
    for text in spans:
        first, _, last = text.upper().partition(":")
        a = canonical(name=first, size=size)
        b = canonical(name=last or first, size=size)
        if a[0] > b[0] or int(a[1:]) > int(b[1:]):
            raise ValueError(f"Reversed range {text}")
        wells.update(
            f"{chr(i)}{c}"
            for i in range(ord(a[0]), ord(b[0]) + 1)
            for c in range(int(a[1:]), int(b[1:]) + 1)
        )
    return wells


def make_map(
    *, size: int, dmso: list[str], pattern: str = "", doses: list[float] | None = None
) -> dict:
    """Draft source coordinates and doses without assigning compound IDs.

    Args:
        size: Destination plate size.
        dmso: Explicit destination well names or ranges.
        pattern: Empty, blocks or interleaved.
        doses: Named CLI settings in top-left, bottom-left and bottom-right order.

    Returns:
        Draft map. Supply compound IDs from the transfer record before analysis.
    """
    result = blank_map(size=size)
    if pattern:
        if size != 384 or pattern not in {"blocks", "interleaved"} or not doses or len(doses) != 3:
            raise ValueError("A transfer needs a 384-well plate and all three named doses")
        if not all(d and math.isfinite(d) and 0 < d <= 1e12 for d in doses):
            raise ValueError("Supply all three positive doses in µM")
        by_position = {(0, 0): doses[0], (1, 0): doses[1], (1, 1): doses[2]}
        for well, annotation in result.items():
            row, col = ord(well[0]) - 65, int(well[1:]) - 1
            if pattern == "blocks":
                quad, source = (row // 8, col // 12), (row % 8, col % 12)
            else:
                quad, source = (row % 2, col % 2), (row // 2, col // 2)
            if quad in by_position:
                compound = f"{ascii_uppercase[source[0]]}{source[1] + 1}"
                annotation.update(
                    role="sample",
                    compound="",
                    source_well=compound,
                    dose_um=by_position[quad],
                )
    for well in region(spans=dmso, size=size):
        if result[well]["role"] == "sample":
            raise ValueError(f"DMSO overlaps a compound at {well}. Check the transfer pattern.")
        result[well].update(role="dmso", compound="DMSO")
    return result


def study(
    *,
    files: list[Path],
    manifest: Path | None = None,
    layout: Path | None = None,
) -> list[Plate]:
    """Load a study once per file and assign one unambiguous design per acquisition.

    Args:
        files: Raw paths in simple mode.
        manifest: Optional study TSV or Excel workbook with a Plates tab.
        layout: Optional shared map for simple mode.

    Returns:
        Plates sorted by identifier with validated pairing keys.
    """
    cache, maps, plates, seen, ids = {}, {}, [], set(), set()
    pairs = defaultdict(list)
    workbooks = {}
    if manifest:
        specs = metadata_table(
            path=manifest.resolve(),
            sheet="Plates",
            required=("file",),
            allowed=FIELDS,
            cache=workbooks,
        )
        base = manifest.resolve().parent
    else:
        specs = [{"file": str(f)} for f in files]
        base = Path.cwd()
    for spec in specs:
        path = (base / spec["file"]).resolve()
        if path not in cache:
            cache[path] = read_file(path=path), digest(path=path)
        copies, fingerprint = cache[path]
        chosen = [r for r in copies if not spec.get("sheet") or spec["sheet"] == r.sheet]
        if not chosen or (manifest and len(chosen) != 1):
            raise ValueError(
                f"Choose exactly one sheet for {path.name} from {[r.sheet for r in copies]}"
            )
        for raw in chosen:
            key = (fingerprint, raw.sheet)
            plate_id = identifier(text=spec.get("plate_id") or raw.identity)
            if key in seen or plate_id in ids:
                raise ValueError(
                    f"Duplicate acquisition or plate_id {plate_id}. Check the manifest."
                )
            seen.add(key)
            ids.add(plate_id)
            size = len(raw.values)
            mapping = (base / spec["layout"]).resolve() if spec.get("layout") else layout
            map_sheet = spec.get("map_sheet") or "Layout"
            if spec.get("map_sheet"):
                mapping = mapping or manifest.resolve()
                if mapping.suffix.lower() != ".xlsx":
                    raise ValueError("map_sheet requires an Excel layout or workbook manifest")
            if mapping:
                map_key = (mapping, size, map_sheet)
                if map_key not in maps:
                    maps[map_key] = load_map(
                        path=mapping, size=size, sheet=map_sheet, cache=workbooks
                    )
                annotations = maps[map_key]
            else:
                annotations = blank_map(size=size)
            assay = (spec.get("assay") or "hibit").lower()
            if assay not in {"hibit", "viability"}:
                raise ValueError("assay must be hibit or viability")
            pair = spec.get("pair", "")
            time_h = float(spec["time_h"]) if spec.get("time_h") else None
            if time_h is not None and (time_h < 0 or not math.isfinite(time_h)):
                raise ValueError(f"Invalid exposure in hours for {plate_id}")
            randomised = (spec.get("randomised") or "unknown").lower()
            if randomised not in {"yes", "no", "unknown"}:
                raise ValueError(f"Use yes, no or unknown for randomised on {plate_id}")
            repeat = spec.get("repeat_type", "").lower()
            if repeat not in {
                "",
                "unknown",
                "biological",
                "technical",
                "reread",
                "single",
                "assumed_biological",
            }:
                raise ValueError(f"Unknown repeat_type for {plate_id}")
            if repeat in {"assumed_biological", "biological", "technical", "reread"} and not (
                spec.get("unit") and spec.get("group")
            ):
                raise ValueError(f"Supply group and unit for {plate_id} with declared repeats")
            if repeat == "unknown" and (spec.get("unit") or spec.get("group")):
                raise ValueError("Leave group and unit blank while repeat_type is unknown")
            plate = Plate(
                read=raw,
                plate_id=plate_id,
                assay=assay,
                pair=pair,
                group=identifier(text=spec.get("group") or plate_id),
                unit=identifier(text=spec.get("unit") or plate_id),
                layout=annotations,
                layout_source=str(mapping or ""),
                cell_line=spec.get("cell_line", ""),
                time_h=time_h,
                batch=spec.get("batch", ""),
                repeat_type=repeat,
                randomised=randomised,
                plate_note=spec.get("plate_note", ""),
            )
            plates.append(plate)
    plates = infer_repeats(plates=plates)
    conditions = defaultdict(set)
    for plate in plates:
        conditions[plate.group].add((plate.cell_line, plate.time_h))
        if plate.pair:
            pairs[identifier(text=plate.pair)].append(plate)
    if any(len(keys) > 1 for keys in conditions.values()):
        raise ValueError("Each group must have consistent cell_line and time_h. Split conditions.")
    for pair, matches in pairs.items():
        if (
            len(matches) != 2
            or {p.assay for p in matches} != {"hibit", "viability"}
            or len({(p.group, p.unit) for p in matches}) != 1
        ):
            raise ValueError(f"Pair {pair} needs one plate of each assay with equal group and unit")
    return sorted(plates, key=lambda p: p.plate_id)
