"""Compute descriptive spatial QC, plate-wise control statistics and concordance."""

from __future__ import annotations

import logging
import math
from dataclasses import asdict, dataclass
from itertools import combinations

import numpy as np
from scipy.stats import rankdata

from .design import validate_plate
from .io import DESCRIPTORS, SHAPES, Plate, numeric

LOG = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class Policy:
    """Configure review thresholds. Flags never remove observations automatically."""

    min_dmso: int = 3
    cv_limit: float = 20.0
    edge_limit: float = 20.0
    z_limit: float = 0.5
    robust_limit: float = 3.5
    low_fraction: float = 0.10
    viability_floor: float = 70.0

    def __post_init__(self) -> None:
        """Reject impossible thresholds before reading a study."""
        if (
            not np.isfinite(list(asdict(self).values())).all()
            or not isinstance(self.min_dmso, int)
            or self.min_dmso < 2
            or self.z_limit > 1
            or not 0 < self.low_fraction < 1
            or min(self.cv_limit, self.edge_limit, self.robust_limit, self.viability_floor) <= 0
        ):
            raise ValueError("Invalid QC threshold. Check limits, control count and Z prime.")


def describe(*, values: list) -> dict:
    """Summarise finite values using the sample SD and an unscaled median absolute deviation."""
    array = np.asarray([x for x in values if x is not None], dtype=float)
    median = float(np.median(array)) if array.size else None
    mean = math.fsum(array) / len(array) if array.size else None
    sd = float(array.std(ddof=1)) if array.size > 1 else None
    return dict(
        n=len(array),
        mean=mean,
        median=median,
        sd=sd,
        mad=float(np.median(abs(array - median))) if array.size else None,
        cv_pct=100 * sd / abs(mean) if mean and sd is not None else None,
        minimum=float(array.min()) if array.size else None,
        maximum=float(array.max()) if array.size else None,
    )


def protocol_audit(*, plates: list[Plate], reference: dict) -> list[dict]:
    """Compare the reference and all embedded fields, retaining exact acquisition settings."""
    rows = []
    for plate in plates:
        group = [p.read.protocol for p in plates if p.assay == plate.assay]
        expected = reference if plate.assay == "hibit" else {}
        keys = sorted(set(expected).union(*group))
        for key in keys:
            actual = plate.read.protocol.get(key)
            target = expected.get(key)
            rows.append(
                dict(
                    plate_id=plate.plate_id,
                    setting=key,
                    recorded=actual,
                    reference=target,
                    differs=target is not None and target != actual,
                    varies=len({p.get(key) for p in group}) > 1,
                )
            )
    return rows


def spatial(*, rows: list[dict]) -> list[dict]:
    """Retain row, column, contiguous quadrant and edge summaries for spatial review."""
    groups = {}
    for row in rows:
        for field in ("row", "column", "block", "edge"):
            groups.setdefault((field, row[field]), []).append(row["raw"])
    return [
        dict(plate_id=rows[0]["plate_id"], axis=key[0], position=key[1], **describe(values=vals))
        for key, vals in groups.items()
    ]


def plate_qc(*, plate: Plate, policy: Policy, audit: list[dict]) -> tuple[dict, list, list]:
    """Compute raw and DMSO-based values without blank subtraction, trimming or imputation.

    Args:
        plate: A single annotated acquisition.
        policy: Advisory thresholds and minimum control count.
        audit: Protocol comparison rows for this acquisition.

    Returns:
        QC record, all physical wells and spatial summary records.
    """
    validate_plate(plate=plate, min_dmso=policy.min_dmso)
    height, width = SHAPES[len(plate.layout)]
    rows = []
    for well, (token, cell) in plate.read.values.items():
        signal, issue = numeric(value=token)
        r, c = ord(well[0]) - 64, int(well[1:])
        block = ("Top" if r <= height // 2 else "Bottom") + (
            " left" if c <= width // 2 else " right"
        )
        rows.append(
            dict(
                plate_id=plate.plate_id,
                assay=plate.assay,
                group=plate.group,
                unit=plate.unit,
                pair=plate.pair,
                repeat_type=plate.repeat_type,
                randomised=plate.randomised,
                **plate.layout[well],
                row=well[0],
                column=c,
                block=block,
                edge=r in {1, height} or c in {1, width},
                raw=signal,
                raw_token="" if signal is not None or token is None else str(token),
                cell=cell,
                flags=[issue] if issue else [],
            )
        )
    stats = describe(values=[w["raw"] for w in rows])
    vehicle = [w for w in rows if w["role"] == "dmso"]
    positive = [w for w in rows if w["role"] == "positive"]
    v = describe(values=[w["raw"] for w in vehicle])
    pos = describe(values=[w["raw"] for w in positive])
    warnings = []
    if plate.repeat_type == "assumed_biological":
        warnings.append("n1 and n2 assumed biological replicates")
    if plate.randomised == "unknown":
        warnings.append("Randomisation unknown. Assumed non-randomised")
    elif plate.randomised == "no":
        warnings.append("Non-randomised design")
    denominator = v["mean"]
    if len(vehicle) != v["n"] or any(w["flags"] for w in vehicle):
        warnings.append("Check invalid or non-positive DMSO readings")
    if v["cv_pct"] is not None and v["cv_pct"] > policy.cv_limit:
        warnings.append("High DMSO CV")
    z_prime = None
    if positive:
        if len({(w["compound"], w["dose_um"]) for w in positive}) != 1:
            warnings.append("Mixed positive controls prevent Z′ calculation")
        elif denominator and pos["n"] >= 2 and pos["mean"] < denominator:
            z_prime = 1 - 3 * (v["sd"] + pos["sd"]) / (denominator - pos["mean"])
            if z_prime < policy.z_limit:
                warnings.append("Low Z′")
        else:
            warnings.append("Check positive controls and signal direction")
    if stats["n"] < len(rows):
        warnings.append("Missing or unreadable wells")
    if stats["sd"] == 0:
        warnings.append("No variation across measured wells")
    if not plate.read.protocol:
        warnings.append("No embedded protocol")
    if any(a["differs"] for a in audit):
        warnings.append("Reference protocol differs")
    if any(a["varies"] for a in audit):
        warnings.append("Settings vary across reads")
    edge = describe(values=[w["raw"] for w in rows if w["edge"]])["median"]
    interior = describe(values=[w["raw"] for w in rows if not w["edge"]])["median"]
    shift = 100 * (edge / interior - 1) if interior and edge is not None else None
    if shift is not None and abs(shift) > policy.edge_limit:
        warnings.append("Edge and interior medians differ")
    for w in rows:
        x = w["raw"]
        z = (
            (x - stats["median"]) / (1.4826 * stats["mad"])
            if x is not None and stats["mad"]
            else None
        )
        if z is not None and abs(z) >= policy.robust_limit:
            w["flags"].append("low_raw" if z < 0 else "high_raw")
        if x is not None and stats["median"] > 0 and x < stats["median"] * policy.low_fraction:
            w["flags"].append("near_floor")
        pct = (
            100 * x / denominator
            if denominator and x is not None and w["role"] != "exclude"
            else None
        )
        ctrl_z = (x - v["median"]) / (1.4826 * v["mad"]) if pct is not None and v["mad"] else None
        w.update(
            flags="|".join(w["flags"]),
            raw_robust_z=z,
            pct_dmso=pct,
            reduction_pct=100 - pct if pct is not None else None,
            log2_ratio=float(np.log2(pct / 100)) if pct is not None and pct > 0 else None,
            dmso_robust_z=ctrl_z,
        )
    flagged = sum(bool(w["flags"]) for w in rows)
    if flagged:
        warnings.append(f"{flagged} flagged")
    status = "review" if warnings else "ready"
    summary = dict(
        plate_id=plate.plate_id,
        assay=plate.assay,
        group=plate.group,
        unit=plate.unit,
        pair=plate.pair,
        reader_id=plate.read.identity,
        **{k: getattr(plate, k) for k in DESCRIPTORS},
        file=plate.read.path.name,
        sheet=plate.read.sheet,
        test_id=plate.read.meta.get("test id", ""),
        test_name=plate.read.meta.get("test name", ""),
        date=plate.read.meta.get("date", ""),
        time=plate.read.meta.get("time", ""),
        size=len(rows),
        status=status,
        warnings=" | ".join(warnings),
        flagged=flagged,
        missing=len(rows) - stats["n"],
        **stats,
        edge_shift_pct=shift,
        dmso_expected=len(vehicle),
        dmso_n=v["n"],
        dmso_mean=v["mean"],
        dmso_median=v["median"],
        dmso_sd=v["sd"],
        dmso_cv_pct=v["cv_pct"],
        positive_n=pos["n"],
        positive_mean=pos["mean"],
        positive_sd=pos["sd"],
        z_prime=z_prime,
        denominator=denominator,
    )
    LOG.log(
        logging.WARNING if warnings else logging.INFO,
        "%s | %s | %d of %d valid | %s",
        plate.plate_id,
        status,
        stats["n"],
        len(rows),
        summary["warnings"],
    )
    return summary, rows, spatial(rows=rows)


def correlation(*, left: list, right: list, ranks: bool = False) -> float | None:
    """Compute Pearson or rank correlation on already paired, finite observations."""
    if len(left) < 3 or not np.ptp(left) or not np.ptp(right):
        return None
    x, y = (rankdata(left), rankdata(right)) if ranks else (left, right)
    return float(np.corrcoef(x, y)[0, 1])


def concordance(*, wells: list[dict]) -> list[dict]:
    """Report address-matched raw agreement separately from matched normalised treatments."""
    buckets = {}
    for row in wells:
        if row["raw"] is not None and row["role"] != "exclude":
            bucket = buckets.setdefault(row["plate_id"], {})
            bucket.setdefault("address", {})[row["well"]] = [row["raw"]]
            if row["role"] == "sample" and row["pct_dmso"] is not None:
                key = (row["compound"], row["dose_um"])
                bucket.setdefault("treatment", {}).setdefault(key, []).append(row["pct_dmso"])
    info = {}
    for row in wells:
        info.setdefault(row["plate_id"], [row["assay"], row["group"], 0])[2] += 1
    result = []
    for a, b in combinations(buckets, 2):
        if info[a][0] != info[b][0]:
            continue
        for mode in ("address", "treatment"):
            idx = 2 if mode == "address" else 1
            if info[a][idx] != info[b][idx]:
                continue
            x, y = buckets[a].get(mode, {}), buckets[b].get(mode, {})
            keys = sorted(x.keys() & y.keys())
            if not keys:
                continue
            left, right = [
                [float(np.median(t[k])) if len(t[k]) > 1 else t[k][0] for k in keys] for t in (x, y)
            ]
            result.append(
                dict(
                    first=a,
                    second=b,
                    match=mode,
                    n=len(keys),
                    pearson=correlation(left=left, right=right),
                    spearman=correlation(left=left, right=right, ranks=True),
                    median_delta=float(np.median(np.subtract(right, left))),
                )
            )
    return result
