"""Dose-level summaries, explicit viability pairing, bounded curves and profile PCA."""

from __future__ import annotations

import warnings
from collections import defaultdict

import numpy as np
from scipy.optimize import OptimizeWarning, curve_fit
from scipy.special import expit

from .qc import Policy, correlation, describe

TREATMENT = ("role", "compound", "dose_um")
STRATA = ("group", "assay", *TREATMENT)
FIT_KEYS = ("bottom", "top", "midpoint_um", "midpoint_se_um", "hill", "r_squared", "rmse")


def grouped(*, rows: list[dict], fields: tuple) -> dict:
    """Partition records by a tuple of exact, pre-validated keys, in encounter order."""
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[k] for k in fields)].append(row)
    return result


def match_viability(*, records: list[dict], policy: Policy) -> list[dict]:
    """Match observations across explicit pairs by treatment, independent of well coordinate."""
    answer = []
    for (pair, role, name, dose), block in grouped(
        rows=records, fields=("pair", *TREATMENT)
    ).items():
        if not pair:
            continue
        metrics = {}
        for assay in ("hibit", "viability"):
            members = [w for w in block if w["assay"] == assay]
            stats = describe(values=[w["pct_dmso"] for w in members])
            metrics[f"{assay}_plate"] = members[0]["plate_id"] if members else ""
            metrics[f"{assay}_n"] = stats["n"]
            metrics[f"{assay}_pct"] = stats["median"]
        viability = metrics["viability_pct"]
        if viability is None or metrics["hibit_pct"] is None:
            status = "missing_partner"
        elif viability < policy.viability_floor:
            status = "low_viability_signal"
        else:
            status = "paired"
        answer.append(
            dict(
                group=block[0]["group"],
                unit=block[0]["unit"],
                pair=pair,
                role=role,
                compound=name,
                dose_um=dose,
                **metrics,
                status=status,
            )
        )
        for row in block:
            row["pair_status"] = status
    return answer


def summarise(*, wells: list[dict], policy: Policy) -> tuple[list, list, list]:
    """Collapse technical wells within a unit before giving each unit equal weight.

    Args:
        wells: All physical wells with plate-specific normalisation already applied.
        policy: Review thresholds for matched viability.

    Returns:
        Paired observations, per-unit medians and cross-unit means with support counts.
    """
    for w in wells:
        w["pair_status"] = "unpaired" if w["role"] in {"sample", "control"} else ""
    records = [w for w in wells if w["role"] in {"sample", "control"}]
    pairs = match_viability(records=records, policy=policy)
    units, doses = [], []
    for key, rows in sorted(grouped(rows=records, fields=STRATA).items()):
        info = dict(zip(STRATA, key, strict=True))
        estimates = []
        for (unit,), bucket in grouped(rows=rows, fields=("unit",)).items():
            stats = describe(values=[w["pct_dmso"] for w in bucket])
            estimates.append(stats["median"])
            units.append(
                dict(
                    **info,
                    unit=unit,
                    well_count=len(bucket),
                    valid_wells=stats["n"],
                    plate_count=len({r["plate_id"] for r in bucket}),
                    pct_dmso=stats["median"],
                    technical_sd=stats["sd"],
                )
            )
        stats = describe(values=estimates)
        mean = stats["mean"]
        doses.append(
            dict(
                **info,
                units_total=len(estimates),
                units_valid=stats["n"],
                well_count=len(rows),
                valid_wells=sum(w["pct_dmso"] is not None for w in rows),
                flagged_wells=sum(bool(w["flags"]) for w in rows),
                pct_dmso=mean,
                reduction_pct=100 - mean if mean is not None else None,
                sd=stats["sd"],
                minimum=stats["minimum"],
                maximum=stats["maximum"],
                pair_status="|".join(sorted({w["pair_status"] for w in rows})),
            )
        )
    return pairs, units, doses


def sigmoid(*, x: np.ndarray, bottom: float, top: float, log_mid: float, hill: float) -> np.ndarray:
    """Evaluate a decreasing four-parameter logistic function on the log10 dose axis."""
    return bottom + (top - bottom) * expit((log_mid - x) * hill * np.log(10))


def fit_curve(*, x: np.ndarray, y: np.ndarray) -> dict:
    """Fit a decreasing exploratory 4PL only to sufficiently informative dose means.

    Args:
        x: Ordered log10 concentrations in micromolar, one per distinct dose.
        y: Matching percentage of DMSO.

    Returns:
        Status and accepted fit parameters, with withheld estimates left blank.
    """
    empty = dict.fromkeys(FIT_KEYS)
    if len(x) < 6:
        return dict(fit_status="fewer_than_six_doses", **empty)
    if y[0] - y[-1] < 20:
        return dict(fit_status="small_or_non_decreasing", **empty)
    if y[-1] - y.min() >= 15:
        return dict(fit_status="rebound", **empty)

    def model(xx: np.ndarray, bottom: float, top: float, log_mid: float, hill: float) -> np.ndarray:
        """Adapt the keyword-only model to SciPy's positional callback API."""
        return sigmoid(x=xx, bottom=bottom, top=top, log_mid=log_mid, hill=hill)

    bounds = ([-50, 0, x[0], 0.1], [200, 300, x[-1], 6.0])
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", OptimizeWarning)
            params, cov = curve_fit(
                model,
                x,
                y,
                p0=[max(0, y.min()), min(250, y.max()), np.median(x), 1.0],
                bounds=bounds,
                maxfev=5000,
            )
    except (RuntimeError, ValueError, OptimizeWarning, FloatingPointError, np.linalg.LinAlgError):
        return dict(fit_status="fit_failed", **empty)
    bottom, top, mid, hill = params
    residuals = y - model(x, *params)
    r2 = 1 - np.sum(residuals**2) / np.sum((y - y.mean()) ** 2)
    if (
        not np.isfinite(cov).all()
        or cov[2, 2] < 0
        or cov[2, 2] > 0.25
        or r2 < 0.9
        or np.any(np.isclose(params, bounds[0]))
        or np.any(np.isclose(params, bounds[1]))
        or sum(x < mid) < 2
        or sum(x > mid) < 2
        or top - bottom < 20
        or not y.min() < (bottom + top) / 2 < y.max()
    ):
        return dict(fit_status="weak_or_unbracketed", **empty)
    return dict(
        fit_status="exploratory",
        bottom=float(bottom),
        top=float(top),
        midpoint_um=float(10**mid),
        midpoint_se_um=float(np.log(10) * 10**mid * np.sqrt(cov[2, 2])),
        hill=float(hill),
        r_squared=float(r2),
        rmse=float(np.sqrt(np.mean(residuals**2))),
    )


def curves(*, doses: list[dict]) -> list[dict]:
    """Calculate observed effects, normalised log-dose area, trend and guarded midpoint fits."""
    answer = []
    for key, block in grouped(rows=doses, fields=STRATA[:-1]).items():
        valid = sorted((r for r in block if r["pct_dmso"] is not None), key=lambda r: r["dose_um"])
        x = np.log10([r["dose_um"] for r in valid])
        y = np.array([r["pct_dmso"] for r in valid], dtype=float)
        area = (
            float(np.sum(np.diff(x) * (y[:-1] + y[1:]) / 2) / (x[-1] - x[0]))
            if len(x) > 1
            else None
        )
        fit = fit_curve(x=x, y=y)
        statuses = sorted({s for r in block for s in r["pair_status"].split("|")})
        answer.append(
            dict(zip(STRATA[:-1], key, strict=True))
            | dict(
                doses_total=len(block),
                doses_valid=len(x),
                min_um=valid[0]["dose_um"] if valid else None,
                max_um=valid[-1]["dose_um"] if valid else None,
                trough_um=valid[int(np.argmin(y))]["dose_um"] if valid else None,
                minimum_pct=float(y.min()) if valid else None,
                rebound_pp=float(y[-1] - y.min()) if len(y) > 1 else None,
                log_area_mean_pct=area,
                spearman=correlation(left=list(x), right=list(y), ranks=True),
                pair_status="|".join(statuses),
                **fit,
            )
        )
    return answer


def pca(*, doses: list[dict]) -> tuple[list, list, list]:
    """Use centred, scaled dose profiles as features and distinct compounds as observations.

    Args:
        doses: One summary per dose, compound, role, assay and group.

    Returns:
        Component scores, feature loadings and a per-group audit, including exclusions.
    """
    scores, loadings, audit = [], [], []
    samples = [r for r in doses if r["role"] == "sample"]
    for (group, assay), block in grouped(rows=samples, fields=("group", "assay")).items():
        levels = sorted({r["dose_um"] for r in block})
        profiles = defaultdict(dict)
        for r in block:
            if r["pct_dmso"] is not None:
                profiles[r["compound"]][r["dose_um"]] = r["pct_dmso"]
        names = sorted(k for k, v in profiles.items() if len(v) == len(levels))
        excluded = sorted({r["compound"] for r in block} - set(names))
        info = dict(group=group, assay=assay)
        result = dict(
            **info,
            complete=len(names),
            excluded="|".join(excluded),
            n_doses=len(levels),
            variable_doses=0,
            pc1_pct=None,
            pc2_pct=None,
            status="need_three_complete_compounds",
        )
        audit.append(result)
        if len(names) < 3:
            continue
        matrix = np.array([[profiles[n][d] for d in levels] for n in names])
        mask = np.ptp(matrix, axis=0) > 1e-10
        result["variable_doses"] = int(mask.sum())
        if mask.sum() < 2:
            result["status"] = "need_two_variable_doses"
            continue
        matrix = matrix[:, mask]
        centre, scale = matrix.mean(axis=0), matrix.std(axis=0, ddof=1)
        z = (matrix - centre) / scale
        _, singular, vt = np.linalg.svd(z, full_matrices=False)
        if singular[1] <= singular[0] * 1e-10:
            result["status"] = "rank_one"
            continue
        axes = vt[:2].copy()
        for axis in axes:
            if axis[np.argmax(abs(axis))] < 0:
                axis *= -1
        var = 100 * singular**2 / sum(singular**2)
        result.update(status="available", pc1_pct=float(var[0]), pc2_pct=float(var[1]))
        for i, coord in enumerate(z @ axes.T):
            scores.append(
                dict(
                    **info,
                    compound=names[i],
                    pc1=float(coord[0]),
                    pc2=float(coord[1]),
                    mean_pct=float(matrix[i].mean()),
                )
            )
        for i, dose in enumerate(np.array(levels)[mask]):
            loadings.append(
                dict(
                    **info,
                    dose_um=float(dose),
                    pc1=float(axes[0, i]),
                    pc2=float(axes[1, i]),
                    centre=float(centre[i]),
                    scale=float(scale[i]),
                )
            )
    return scores, loadings, audit
