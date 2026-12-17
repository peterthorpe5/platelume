"""Strict, auditable readers for endpoint workbooks, well maps and tidy TSV files."""

from __future__ import annotations

import csv
import hashlib
import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path
from string import ascii_uppercase
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

LOG = logging.getLogger(__name__)
SHAPES = {96: (8, 12), 384: (16, 24)}
ROLES = ("unassigned", "dmso", "sample", "control", "positive", "blank", "exclude")
MAP_FIELDS = ("well", "role", "compound", "dose_um", "source_plate", "source_well", "well_note")
DESCRIPTORS = ("cell_line", "time_h", "batch", "repeat_type", "randomised", "plate_note")
FIELDS = (
    "file",
    "sheet",
    "plate_id",
    "assay",
    "group",
    "unit",
    "pair",
    "layout",
    "map_sheet",
    *DESCRIPTORS,
)
SETTINGS = (
    "measurement type",
    "microplate name",
    "measurement interval time [s]",
    "optic module",
    "emission",
    "gain",
    "well(s) used for gain adjustment",
    "gain obtained by",
    "focal height [mm]",
    "well used for focus adjustment",
    "glow correction factor [%]",
    "spoon type",
    "reading direction",
    "target temperature [°c]",
)


@dataclass(frozen=True, kw_only=True)
class Read:
    """Hold one raw acquisition with reader identifiers, raw tokens and cell addresses."""

    path: Path
    sheet: str
    identity: str
    meta: dict[str, str]
    protocol: dict[str, str]
    values: dict[str, tuple[object, str]]


@dataclass(frozen=True, kw_only=True)
class Plate:
    """Associate a read with a validated study design and well annotations."""

    read: Read
    plate_id: str
    assay: str
    group: str
    unit: str
    pair: str
    layout: dict[str, dict]
    layout_source: str = ""
    cell_line: str = ""
    time_h: float | None = None
    batch: str = ""
    repeat_type: str = ""
    randomised: str = "unknown"
    plate_note: str = ""


def digest(*, path: Path) -> str:
    """Return a reproducible SHA-256 digest without loading an entire file into RAM."""
    hash_object = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1048576), b""):
            hash_object.update(chunk)
    return hash_object.hexdigest()


def addresses(*, size: int) -> list[str]:
    """List canonical plate positions in physical row order."""
    if size not in SHAPES:
        raise ValueError(f"Unsupported size {size}. Use 96 or 384.")
    height, width = SHAPES[size]
    return [f"{r}{c}" for r in ascii_uppercase[:height] for c in range(1, width + 1)]


def canonical(*, name: str, size: int) -> str:
    """Normalise an address such as a01, checking both dimensions."""
    match = re.fullmatch(r"([A-P])0?([1-9]|1\d|2[0-4])", name.strip().upper())
    height, width = SHAPES[size]
    if not match or match[1] >= ascii_uppercase[height] or int(match[2]) > width:
        raise ValueError(f"Invalid well {name!r} for {size} wells")
    return f"{match[1]}{int(match[2])}"


def numeric(*, value: object) -> tuple[float | None, str]:
    """Parse a single raw signal, preserving zero and flagging reader error tokens."""
    token = "" if value is None else str(value).strip()
    if not token or token.upper() in {"NA", "N/A", "NAN", "-", "ND", "#N/A"}:
        return None, "missing"
    if token.startswith("="):
        return None, "formula"
    if token.upper().startswith(("OVER", "SAT", "OVR", ">")):
        return None, "overflow"
    try:
        signal = float(token)
    except ValueError:
        return None, "invalid"
    if not math.isfinite(signal) or abs(signal) > 1e40 or 0 < abs(signal) < 1e-30 or "_" in token:
        return None, "invalid"
    return signal, "nonpositive" if signal <= 0 else ""


def read_tsv(*, path: Path, required: tuple, allowed: tuple) -> list[dict[str, str]]:
    """Read UTF-8 TSV records, rejecting duplicate fields and malformed rows.

    Args:
        path: Tab-delimited file with a header.
        required: Column names that must be present.
        allowed: All supported columns in this schema.

    Returns:
        Clean records preserving text identifiers.
    """
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t", strict=True)
        header = reader.fieldnames or []
        if (
            len(set(header)) != len(header)
            or set(required) - set(header)
            or set(header) - set(allowed)
        ):
            raise ValueError(f"{path.name} requires {required}, supports {allowed}. Found {header}")
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path.name} has a ragged row at line {reader.line_num}")
            clean = {k: v.strip() for k, v in row.items()}
            if any(re.search(r"[\x00-\x1f]", val) for val in clean.values()):
                raise ValueError(f"Unexpected control character in {path.name}")
            rows.append(clean)
    if not rows:
        raise ValueError(f"Empty table {path.name}")
    return rows


def metadata_table(
    *, path: Path, sheet: str, required: tuple, allowed: tuple, cache: dict | None = None
) -> list[dict[str, str]]:
    """Read a TSV or one named Excel metadata sheet without evaluating formulae.

    Args:
        path: Metadata workbook or TSV.
        sheet: Worksheet name for Excel, ignored for TSV.
        required: Required header keys.
        allowed: Full set of permitted header keys.
        cache: Per-study workbook cache for designs with multiple tabs.

    Returns:
        Validated records with any surrounding whitespace removed.
    """
    if path.suffix.lower() == ".tsv":
        return read_tsv(path=path, required=required, allowed=allowed)
    if path.suffix.lower() != ".xlsx":
        raise ValueError(f"Use .xlsx or .tsv metadata for {path.name}")
    sheets = cache if cache is not None else {}
    if path not in sheets:
        sheets[path] = sheet_records(path=path)
    if sheet not in sheets[path]:
        raise ValueError(f"Missing metadata sheet {sheet!r} in {path.name}")
    rows = sheets[path][sheet]
    for offset, row in enumerate(rows[:25]):
        names = [str(v).strip() if v is not None else "" for v in row]
        if set(required).issubset(names):
            index = offset
            break
    else:
        raise ValueError(f"{sheet} needs a header containing {required} in the first 25 rows")
    headers = [k for k in names if k]
    if len(headers) != len(set(headers)) or set(headers) - set(allowed):
        raise ValueError(
            f"Invalid or repeated metadata fields in {sheet}. Supported fields {allowed}"
        )
    result = []
    for line, values in enumerate(rows[index + 1 :], index + 2):
        record = {}
        for k, v in zip(names, values, strict=True):
            text = "" if v is None else str(v).strip()
            if text and (not k or text.startswith("=") or not text.isprintable()):
                raise ValueError(f"Unexpected cell or formula in {sheet}, row {line}")
            if k:
                record[k] = text
        if any(record.values()):
            result.append(record)
    if not result:
        raise ValueError(f"Empty metadata sheet {sheet}")
    return result


def write_tsv(*, path: Path, rows: list[dict], fields: tuple | list | None = None) -> None:
    """Write a TSV with blank missing values and spreadsheet-safe text cells."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fields or list(rows[0]), delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        for row in rows:
            safe = {}
            for key, val in row.items():
                if isinstance(val, str) and val.lstrip().startswith(("=", "+", "-", "@")):
                    val = "'" + val
                safe[key] = val
            writer.writerow(safe)


def sheet_records(*, path: Path) -> dict[str, list[tuple]]:
    """Read small endpoint sheets without executing macros, links or formulae."""
    try:
        book = load_workbook(filename=path, read_only=True, data_only=False, keep_links=False)
        try:
            records = {}
            for sheet in book.worksheets:
                if (sheet.max_row or 0) > 5000 or (sheet.max_column or 0) > 256:
                    raise ValueError(f"{sheet.title} exceeds the endpoint worksheet limits")
                rows = []
                for i, row in enumerate(sheet.values):
                    if i >= 5000 or len(row) > 256:
                        raise ValueError(f"{sheet.title} exceeds the endpoint worksheet limits")
                    rows.append(row)
                width = max((len(r) for r in rows), default=0)
                records[sheet.title] = [r + (None,) * (width - len(r)) for r in rows]
            return records
        finally:
            book.close()
    except (BadZipFile, ParseError, KeyError, InvalidFileException) as exc:
        raise ValueError(f"Unreadable Excel workbook {path.name}") from exc


def metadata(*, rows: list[tuple]) -> tuple[dict, dict]:
    """Read named acquisition and optical settings, omitting operator and system paths."""
    meta, settings = {}, {}
    for row in rows:
        if not row or not isinstance(row[0], str):
            continue
        label, sep, inline = row[0].partition(":")
        label = label.strip().lower()
        if not sep:
            continue
        value = inline.strip() or (
            str(row[1]).strip() if len(row) > 1 and row[1] is not None else ""
        )
        if label in ("test id", "test name", "id1", "date", "time"):
            meta[label] = value
        if label in SETTINGS:
            settings[label] = value
    return meta, settings


def reference_settings(*, path: Path) -> dict:
    """Require a single unambiguous protocol in a separate reference workbook."""
    options = [metadata(rows=rows)[1] for rows in sheet_records(path=path).values()]
    settings = [s for s in options if s]
    if not settings or any(s != settings[0] for s in settings):
        raise ValueError("Supply a reference workbook with one consistent protocol")
    return settings[0]


def grid(*, rows: list[tuple], title: str) -> dict:
    """Locate a single labelled matrix, accepting an offset but never guessing orientation.

    Args:
        rows: Excel rows, including header and any descriptive text.
        title: Source worksheet, used in error messages.

    Returns:
        A mapping from well to raw token and original Excel cell, or empty for unrelated sheets.
    """
    candidates = []
    markers = [
        i
        for i, row in enumerate(rows)
        if any(str(token).strip().lower().startswith("raw data") for token in row)
    ]
    for i, row in enumerate(rows[:-1]):
        for start in range(1, len(row) - 1):
            if tuple(str(x).strip() for x in row[start : start + 2]) != ("1", "2"):
                continue
            if str(rows[i + 1][start - 1]).strip().upper() != "A":
                continue
            if markers and not any(0 < i - m <= 3 for m in markers):
                continue
            labels = [str(c).strip() for c in row[start:]]
            while labels and labels[-1] in {"", "None"}:
                labels.pop()
            width = len(labels)
            if width not in (12, 24) or labels != [str(c + 1) for c in range(width)]:
                raise ValueError(f"{title} has invalid column labels")
            height = 8 if width == 12 else 16
            body = rows[i + 1 : i + 1 + height]
            if [str(r[start - 1]).strip().upper() for r in body] != list(ascii_uppercase[:height]):
                raise ValueError(f"{title} has missing or out-of-order rows")
            candidates.append(
                {
                    f"{ascii_uppercase[r]}{c + 1}": (
                        record[start + c],
                        f"{get_column_letter(start + c + 1)}{i + r + 2}",
                    )
                    for r, record in enumerate(body)
                    for c in range(width)
                }
            )
    if len(candidates) > 1 or (not candidates and (markers or "end point" in title.lower())):
        raise ValueError(f"Expected one unambiguous endpoint grid in {title}")
    return candidates[0] if candidates else {}


def excel_reads(*, path: Path) -> list[Read]:
    """Match embedded protocols by Test ID, never by worksheet order."""
    sheets = sheet_records(path=path)
    protocols, matrices = {}, []
    labelled = {
        title
        for title, rows in sheets.items()
        if any(str(c).strip().lower().startswith("raw data") for row in rows for c in row)
    }
    for title, rows in sheets.items():
        meta, settings = metadata(rows=rows)
        key = meta.get("test id")
        if settings and key:
            if key in protocols and protocols[key] != settings:
                raise ValueError(f"Contradictory protocols for Test ID {key}")
            protocols[key] = settings
        if "protocol information" in title.lower():
            continue
        if labelled and title not in labelled:
            if "end point" in title.lower():
                raise ValueError(f"Missing raw data label in {title}")
            continue
        values = grid(rows=rows, title=title)
        if values:
            matrices.append((title, meta, values, settings))
    reads = []
    for title, meta, values, settings in matrices:
        protocol = protocols.get(meta.get("test id"), settings)
        size_label = re.search(r"\b(96|384)\b", protocol.get("microplate name", ""))
        if size_label and int(size_label[1]) != len(values):
            raise ValueError(f"Plate size disagrees with protocol in {title}")
        identity = meta.get("id1") or f"{path.stem}_{meta.get('test id') or title}"
        reads.append(
            Read(
                path=path,
                sheet=title,
                identity=identity,
                meta=meta,
                protocol=protocol,
                values=values,
            )
        )
    return reads


def long_reads(*, path: Path) -> list[Read]:
    """Read generic well-level endpoint exports with explicit size for sparse plates."""
    rows = read_tsv(
        path=path, required=("well", "raw"), allowed=("well", "raw", "plate_id", "size")
    )
    blocks = {}
    for i, row in enumerate(rows, 2):
        blocks.setdefault(row.get("plate_id") or path.stem, []).append((i, row))
    reads = []
    for identity, block in blocks.items():
        sizes = {int(row.get("size") or len(block)) for _, row in block}
        if len(sizes) != 1:
            raise ValueError(f"Inconsistent size for {identity}")
        size = sizes.pop()
        values = dict.fromkeys(addresses(size=size), (None, ""))
        for line, row in block:
            well = canonical(name=row["well"], size=size)
            if values[well][1]:
                raise ValueError(f"Duplicate well {well} in {identity}")
            values[well] = (row["raw"], f"line {line}")
        reads.append(
            Read(path=path, sheet=identity, identity=identity, meta={}, protocol={}, values=values)
        )
    return reads


def read_file(*, path: Path) -> list[Read]:
    """Dispatch a supported raw file and fail explicitly on empty or unsupported input."""
    LOG.info("Reading %s", path.name)
    ext = path.suffix.lower()
    if ext not in (".xlsx", ".tsv"):
        raise ValueError(f"Expected .xlsx or .tsv, received {path.name}")
    reads = excel_reads(path=path) if ext == ".xlsx" else long_reads(path=path)
    if not reads:
        raise ValueError(f"No endpoint data in {path.name}. Use --reference for a protocol.")
    return reads
