"use strict";
// Keep exported table names and eligibility rules in step with the Python implementation.
const finite = Number.isFinite;
function sum(values) {
  let value = 0,
    correction = 0;
  for (const x of values) {
    const next = value + x;
    correction += Math.abs(value) >= Math.abs(x) ? value - next + x : x - next + value;
    value = next;
  }
  return value + correction;
}
const average = (xs) => (xs.length ? sum(xs) / xs.length : null);
function median(xs) {
  if (!xs.length) return null;
  const v = [...xs].sort(cmp),
    n = Math.floor(v.length / 2);
  return (v[n] + v[v.length - n - 1]) / 2;
}
function describe(values) {
  const v = values.filter(finite),
    n = v.length,
    m = average(v),
    mid = median(v);
  const sd = n > 1 ? Math.sqrt(sum(v.map((x) => (x - m) ** 2)) / (n - 1)) : null;
  return {
    n,
    mean: m,
    median: mid,
    sd,
    mad: median(v.map((x) => Math.abs(x - mid))),
    cv_pct: m && sd !== null ? (100 * sd) / Math.abs(m) : null,
    minimum: n ? Math.min(...v) : null,
    maximum: n ? Math.max(...v) : null,
  };
}
function groups(rows, keys) {
  const map = new Map();
  for (const row of rows) {
    const key = JSON.stringify(keys.map((k) => row[k]));
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(row);
  }
  return map;
}
const pick = (object, keys) => Object.fromEntries(keys.map((k) => [k, object[k]]));
function ranks(xs) {
  const order = series(xs.length).sort((i, j) => xs[i] - xs[j]),
    out = [];
  for (let i = 0; i < order.length;) {
    let j = i + 1;
    while (j < order.length && xs[order[j]] === xs[order[i]]) j++;
    for (let k = i; k < j; k++) out[order[k]] = (i + j + 1) / 2;
    i = j;
  }
  return out;
}
const dot = (a, b) => sum(a.map((x, i) => x * b[i]));
function correlation(a, b, rank = false) {
  if (a.length < 3 || a.every((x) => x === a[0]) || b.every((y) => y === b[0])) return null;
  const centre = (v) => {
    const m = average(v);
    return v.map((x) => x - m);
  };
  const x = centre(rank ? ranks(a) : a),
    y = centre(rank ? ranks(b) : b);
  return Math.min(1, Math.max(-1, dot(x, y) / Math.sqrt(dot(x, x) * dot(y, y))));
}
function protocolAudit(plates, settings) {
  const result = [];
  for (const p of plates) {
    const peers = plates.filter((a) => a.assay === p.assay),
      ref = p.assay === "hibit" ? settings : {};
    const fields = distinct([
      ...Object.keys(ref),
      ...peers.flatMap((q) => Object.keys(q.protocol)),
    ]).sort();
    for (const setting of fields) {
      const recorded = p.protocol[setting] ?? null,
        reference = ref[setting] ?? null;
      result.push({
        plate_id: p.plate_id,
        setting,
        recorded,
        reference,
        differs: reference !== null && recorded !== reference,
        varies: peers.some((q) => q.protocol[setting] !== p.protocol[setting]),
      });
    }
  }
  return result;
}
function inspectPlate(p, policy, audit) {
  const size = p.values.length,
    width = size === 384 ? 24 : 12,
    height = size / width;
  const ids = pick(p, ["plate_id", "assay", "group", "unit", "pair"]);
  const rows = p.layout.map((w, i) => {
    const [token, cell] = p.values[i],
      [raw, issue] = rawNumber(token);
    const column = (i % width) + 1,
      r = Math.floor(i / width) + 1;
    const block = (r <= height / 2 ? "Top" : "Bottom") + (column <= width / 2 ? " left" : " right");
    return {
      ...ids,
      repeat_type: p.repeat_type,
      randomised: p.randomised,
      ...w,
      row: w.well[0],
      column,
      block,
      edge: r === 1 || r === height || column === 1 || column === width,
      raw,
      raw_token: raw === null ? token : "",
      cell,
      flags: issue ? [issue] : [],
    };
  });
  const stats = (block) => describe(block.map((w) => w.raw)),
    all = stats(rows);
  const vehicle = rows.filter((w) => w.role === "dmso"),
    positive = rows.filter((w) => w.role === "positive"),
    v = stats(vehicle),
    pos = stats(positive);
  const denominator = v.mean,
    warnings = [];
  if (p.repeat_type === "assumed_biological")
    warnings.push("n1 and n2 assumed biological replicates");
  if (p.randomised === "unknown") warnings.push("Randomisation unknown. Assumed non-randomised");
  else if (p.randomised === "no") warnings.push("Non-randomised design");
  if (vehicle.some((w) => w.flags.length))
    warnings.push("Check invalid or non-positive DMSO readings");
  if (v.cv_pct !== null && v.cv_pct > policy.cv_limit) warnings.push("High DMSO CV");
  let z_prime = null;
  if (positive.length) {
    if (groups(positive, ["compound", "dose_um"]).size !== 1)
      warnings.push("Mixed positive controls prevent Z′ calculation");
    else if (pos.n >= 2 && pos.mean < denominator) {
      z_prime = 1 - (3 * (v.sd + pos.sd)) / (denominator - pos.mean);
      if (z_prime < policy.z_limit) warnings.push("Low Z′");
    } else warnings.push("Check positive controls and signal direction");
  }
  if (all.n < size) warnings.push("Missing or unreadable wells");
  if (all.sd === 0) warnings.push("No variation across measured wells");
  if (!Object.keys(p.protocol).length) warnings.push("No embedded protocol");
  if (audit.some((x) => x.differs)) warnings.push("Reference protocol differs");
  if (audit.some((x) => x.varies)) warnings.push("Settings vary across reads");
  const edge = stats(rows.filter((w) => w.edge)).median,
    interior = stats(rows.filter((w) => !w.edge)).median;
  const edge_shift_pct = interior && edge !== null ? 100 * (edge / interior - 1) : null;
  if (edge_shift_pct !== null && Math.abs(edge_shift_pct) > policy.edge_limit)
    warnings.push("Edge and interior medians differ");
  const positions = new Map();
  for (const w of rows) {
    for (const axis of ["row", "column", "block", "edge"]) {
      const position = w[axis],
        key = axis + "_" + position;
      if (!positions.has(key))
        positions.set(key, { plate_id: p.plate_id, axis, position, values: [] });
      positions.get(key).values.push(w.raw);
    }
    const x = w.raw,
      d = x !== null && w.role !== "exclude" ? (100 * x) / denominator : null;
    const z = x !== null && all.mad ? (x - all.median) / (1.4826 * all.mad) : null;
    if (z !== null && Math.abs(z) >= policy.robust_limit)
      w.flags.push(z < 0 ? "low_raw" : "high_raw");
    if (x !== null && all.median > 0 && x < all.median * policy.low_fraction)
      w.flags.push("near_floor");
    Object.assign(w, {
      flags: w.flags.join("|"),
      raw_robust_z: z,
      pct_dmso: d,
      reduction_pct: d === null ? null : 100 - d,
      log2_ratio: d > 0 ? Math.log2(d / 100) : null,
      dmso_robust_z: d !== null && v.mad ? (x - v.median) / (1.4826 * v.mad) : null,
    });
  }
  const flagged = rows.filter((w) => w.flags).length;
  if (flagged) warnings.push(flagged + " flagged");
  const summary = {
    ...ids,
    reader_id: p.identity,
    ...pick(p, CONFIG.descriptors),
    file: p.file,
    sheet: p.sheet,
    test_id: p.meta["test id"] || "",
    test_name: p.meta["test name"] || "",
    date: p.meta.date || "",
    time: p.meta.time || "",
    size,
    status: warnings.length ? "review" : "ready",
    warnings: warnings.join(" | "),
    flagged,
    missing: size - all.n,
    ...all,
    edge_shift_pct,
    dmso_expected: vehicle.length,
    dmso_n: v.n,
    dmso_mean: v.mean,
    dmso_median: v.median,
    dmso_sd: v.sd,
    dmso_cv_pct: v.cv_pct,
    positive_n: pos.n,
    positive_mean: pos.mean,
    positive_sd: pos.sd,
    z_prime,
    denominator,
  };
  return {
    summary,
    rows,
    spatial: Array.from(positions.values(), ({ values, ...info }) => ({
      ...info,
      ...describe(values),
    })),
  };
}
function agreementTable(wells) {
  const result = [],
    plates = Array.from(groups(wells, ["plate_id"]).values(), (rows) => {
      const valid = rows.filter((r) => r.raw !== null && r.role !== "exclude");
      const address = new Map(valid.map((r) => [r.well, r.raw]));
      const treatments = groups(
        valid.filter((r) => r.role === "sample"),
        ["compound", "dose_um"],
      );
      const treatment = new Map(
        Array.from(treatments, ([k, v]) => [k, median(v.map((r) => r.pct_dmso))]),
      );
      return {
        ...pick(rows[0], ["plate_id", "group", "assay"]),
        size: rows.length,
        address,
        treatment,
      };
    });
  for (const [i, a] of plates.entries()) {
    for (const b of plates.slice(i + 1)) {
      if (a.assay !== b.assay) continue;
      for (const match of ["address", "treatment"]) {
        if (match === "address" ? a.size !== b.size : a.group !== b.group) continue;
        const keys = Array.from(a[match].keys()).filter((k) => b[match].has(k));
        if (!keys.length) continue;
        const [x, y] = [a, b].map((p) => keys.map((k) => p[match].get(k)));
        result.push({
          first: a.plate_id,
          second: b.plate_id,
          match,
          n: x.length,
          pearson: correlation(x, y),
          spearman: correlation(x, y, true),
          median_delta: median(y.map((v, j) => v - x[j])),
        });
      }
    }
  }
  return result;
}
const treatment = ["role", "compound", "dose_um"],
  strata = ["group", "assay", ...treatment];
function summarise(wells, policy) {
  const paired = [],
    doses = [],
    units = [],
    records = [];
  for (const w of wells) {
    w.pair_status = ["sample", "control"].includes(w.role) ? "unpaired" : "";
    if (w.pair_status) records.push(w);
  }
  for (const block of groups(records, ["pair", ...treatment]).values()) {
    const p = block[0];
    if (!p.pair) continue;
    const item = pick(p, ["group", "unit", "pair", ...treatment]);
    for (const assay of ["hibit", "viability"]) {
      const members = block.filter((w) => w.assay === assay);
      const v = describe(members.map((w) => w.pct_dmso));
      item[assay + "_plate"] = members[0]?.plate_id || "";
      item[assay + "_n"] = v.n;
      item[assay + "_pct"] = v.median;
    }
    item.status =
      item.viability_pct === null || item.hibit_pct === null
        ? "missing_partner"
        : item.viability_pct < policy.viability_floor
          ? "low_viability_signal"
          : "paired";
    paired.push(item);
    block.forEach((w) => (w.pair_status = item.status));
  }
  const buckets = Array.from(groups(records, strata).values()).sort((a, b) => {
    for (const key of strata) {
      const delta = cmp(a[0][key], b[0][key]);
      if (delta) return delta;
    }
    return 0;
  });
  for (const block of buckets) {
    const info = pick(block[0], strata),
      estimates = [];
    for (const rows of groups(block, ["unit"]).values()) {
      const v = describe(rows.map((w) => w.pct_dmso));
      estimates.push(v.median);
      units.push({
        ...info,
        unit: rows[0].unit,
        well_count: rows.length,
        valid_wells: v.n,
        plate_count: distinct(rows.map((w) => w.plate_id)).length,
        pct_dmso: v.median,
        technical_sd: v.sd,
      });
    }
    const v = describe(estimates);
    doses.push({
      ...info,
      units_total: estimates.length,
      units_valid: v.n,
      well_count: block.length,
      valid_wells: block.filter((w) => w.pct_dmso !== null).length,
      flagged_wells: block.filter((w) => w.flags).length,
      pct_dmso: v.mean,
      reduction_pct: v.mean === null ? null : 100 - v.mean,
      sd: v.sd,
      minimum: v.minimum,
      maximum: v.maximum,
      pair_status: distinct(block.map((w) => w.pair_status))
        .sort()
        .join("|"),
    });
  }
  return { paired, doses, units };
}
function doseCurves(doses) {
  const keys = strata.slice(0, -1);
  return Array.from(groups(doses, keys).values(), (block) => {
    const v = block.filter((r) => r.pct_dmso !== null),
      x = v.map((r) => Math.log10(r.dose_um)),
      y = v.map((r) => r.pct_dmso);
    const trough = y.length ? Math.min(...y) : null;
    const area =
      x.length > 1
        ? sum(x.slice(1).map((d, i) => ((d - x[i]) * (y[i] + y[i + 1])) / 2)) / (x.at(-1) - x[0])
        : null;
    return {
      ...pick(block[0], keys),
      doses_total: block.length,
      doses_valid: x.length,
      min_um: v[0]?.dose_um ?? null,
      max_um: v.at(-1)?.dose_um ?? null,
      trough_um: v[y.indexOf(trough)]?.dose_um ?? null,
      minimum_pct: trough,
      rebound_pp: y.length > 1 ? y.at(-1) - trough : null,
      log_area_mean_pct: area,
      spearman: correlation(x, y, true),
      pair_status: distinct(block.flatMap((r) => r.pair_status.split("|")))
        .sort()
        .join("|"),
      ...fitCurve(x, y),
    };
  });
}
function analyseStudy({ plates, settings, policy }) {
  const protocols = protocolAudit(plates, settings),
    plate_qc = [],
    wells = [],
    spatial = [];
  for (const p of plates) {
    const block = inspectPlate(
      p,
      policy,
      protocols.filter((a) => a.plate_id === p.plate_id),
    );
    plate_qc.push(block.summary);
    wells.push(...block.rows);
    spatial.push(...block.spatial);
  }
  const { paired, units, doses } = summarise(wells, policy);
  return {
    plate_qc,
    wells,
    spatial,
    protocols,
    agreement: agreementTable(wells),
    paired,
    units,
    doses,
    curves: doseCurves(doses),
    ...profilePCA(doses),
  };
}
