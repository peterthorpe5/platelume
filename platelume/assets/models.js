"use strict";
// One-sided Jacobi SVD. Rotate centred, scaled columns directly to retain rank information.
function components(matrix) {
  const n = matrix[0].length;
  const columns = series(n).map((j) => matrix.map((row) => row[j]));
  const axes = series(n).map((i) => series(n).map((j) => Number(i === j)));
  for (let sweep = 0; sweep < 80; sweep++) {
    let rotated = false;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = dot(columns[i], columns[i]),
          b = dot(columns[j], columns[j]),
          cross = dot(columns[i], columns[j]);
        if (Math.min(a, b) < 1e-26 || Math.abs(cross) <= 1e-14 * Math.sqrt(a * b)) continue;
        const zeta = (b - a) / (2 * cross),
          t = (zeta < 0 ? -1 : 1) / (Math.abs(zeta) + Math.hypot(1, zeta));
        const c = 1 / Math.hypot(1, t),
          s = t * c;
        for (const data of [columns, axes]) {
          for (let k = 0; k < data[i].length; k++) {
            const left = data[i][k],
              right = data[j][k];
            data[i][k] = c * left - s * right;
            data[j][k] = s * left + c * right;
          }
        }
        rotated = true;
      }
    }
    if (!rotated) break;
    if (sweep === 79) return null;
  }
  return axes
    .map((a, i) => {
      const peak = a.reduce((x, y) => (Math.abs(x) >= Math.abs(y) ? x : y));
      return { axis: a.map((v) => (peak < 0 ? -v : v)), variance: dot(columns[i], columns[i]) };
    })
    .sort((a, b) => b.variance - a.variance);
}
function profilePCA(doses) {
  const pca_scores = [],
    pca_loadings = [],
    pca_audit = [];
  for (const block of groups(
    doses.filter((r) => r.role === "sample"),
    ["group", "assay"],
  ).values()) {
    const levels = distinct(block.map((r) => r.dose_um)).sort(cmp),
      profiles = new Map();
    for (const r of block) {
      if (!profiles.has(r.compound)) profiles.set(r.compound, new Map());
      if (r.pct_dmso !== null) profiles.get(r.compound).set(r.dose_um, r.pct_dmso);
    }
    const all = Array.from(profiles.keys()).sort(),
      names = all.filter((n) => profiles.get(n).size === levels.length);
    const info = pick(block[0], ["group", "assay"]);
    const audit = {
      ...info,
      complete: names.length,
      excluded: all.filter((n) => profiles.get(n).size !== levels.length).join("|"),
      n_doses: levels.length,
      variable_doses: 0,
      pc1_pct: null,
      pc2_pct: null,
      status: "need_three_complete_compounds",
    };
    pca_audit.push(audit);
    if (names.length < 3) continue;
    const cols = levels
      .map((dose_um) => ({ dose_um, ...describe(names.map((n) => profiles.get(n).get(dose_um))) }))
      .filter((col) => col.maximum - col.minimum > 1e-10);
    audit.variable_doses = cols.length;
    if (cols.length < 2) {
      audit.status = "need_two_variable_doses";
      continue;
    }
    if (cols.length > 128) {
      audit.status = "use_python_for_over_128_doses";
      continue;
    }
    const matrix = names.map((n) => cols.map((c) => profiles.get(n).get(c.dose_um)));
    const z = matrix.map((row) => row.map((x, i) => (x - cols[i].mean) / cols[i].sd));
    const model = components(z);
    if (!model) {
      audit.status = "svd_did_not_converge";
      continue;
    }
    const [a, b] = model,
      total = sum(model.map((r) => r.variance));
    if (b.variance <= 1e-20 * a.variance) {
      audit.status = "rank_one";
      continue;
    }
    Object.assign(audit, {
      status: "available",
      pc1_pct: (100 * a.variance) / total,
      pc2_pct: (100 * b.variance) / total,
    });
    names.forEach((compound, i) =>
      pca_scores.push({
        ...info,
        compound,
        pc1: dot(z[i], a.axis),
        pc2: dot(z[i], b.axis),
        mean_pct: average(matrix[i]),
      }),
    );
    cols.forEach((col, i) =>
      pca_loadings.push({
        ...info,
        dose_um: col.dose_um,
        pc1: a.axis[i],
        pc2: b.axis[i],
        centre: col.mean,
        scale: col.sd,
      }),
    );
  }
  return { pca_scores, pca_loadings, pca_audit };
}
// Pivoted elimination on the small normal equations for a four-parameter logistic model.
function solve4(matrix, rhs) {
  const a = matrix.map((row, i) => [...row, rhs[i]]);
  for (let i = 0; i < 4; i++) {
    let peak = i;
    for (let j = i + 1; j < 4; j++) if (Math.abs(a[j][i]) > Math.abs(a[peak][i])) peak = j;
    if (Math.abs(a[peak][i]) < 1e-16 || !finite(a[peak][i])) return null;
    [a[i], a[peak]] = [a[peak], a[i]];
    const divisor = a[i][i];
    for (let k = i; k < 5; k++) a[i][k] /= divisor;
    for (let j = 0; j < 4; j++) {
      if (j === i) continue;
      const scale = a[j][i];
      for (let k = i; k < 5; k++) a[j][k] -= scale * a[i][k];
    }
  }
  return a.map((row) => row[4]);
}
function fitCurve(x, y) {
  const skip = (fit_status) => ({
    fit_status,
    bottom: null,
    top: null,
    midpoint_um: null,
    midpoint_se_um: null,
    hill: null,
    r_squared: null,
    rmse: null,
  });
  if (x.length < 6) return skip("fewer_than_six_doses");
  if (y[0] - y.at(-1) < 20) return skip("small_or_non_decreasing");
  if (y.at(-1) - Math.min(...y) >= 15) return skip("rebound");
  const low = [-50, 0, x[0], 0.1],
    high = [200, 300, x.at(-1), 6];
  let p = [Math.max(0, Math.min(...y)), Math.min(250, Math.max(...y)), median(x), 1];
  if (p.some((v, i) => v < low[i] || v > high[i])) return skip("fit_failed");
  function evaluate([b, t, m, h]) {
    const jacobian = [[], [], [], []];
    const residuals = x.map((xx, i) => {
      const w = 1 / (1 + 10 ** ((xx - m) * h)),
        slope = (t - b) * Math.LN10 * w * (1 - w);
      jacobian[0].push(1 - w);
      jacobian[1].push(w);
      jacobian[2].push(h * slope);
      jacobian[3].push((m - xx) * slope);
      return y[i] - (b + (t - b) * w);
    });
    return {
      sse: dot(residuals, residuals),
      normal: jacobian.map((a) => jacobian.map((b) => dot(a, b))),
      rhs: jacobian.map((a) => dot(a, residuals)),
    };
  }
  let fit = evaluate(p),
    lambda = 0.001,
    converged = false;
  for (let pass = 0; pass < 300; pass++) {
    const normal = fit.normal.map((row, i) =>
      row.map((v, j) => (i === j ? v + lambda * Math.max(1e-8, v) : v)),
    );
    const step = solve4(normal, fit.rhs);
    if (!step) break;
    const trial = p.map((v, i) => Math.max(low[i], Math.min(high[i], v + step[i]))),
      next = evaluate(trial);
    if (next.sse <= fit.sse) {
      const gain = fit.sse - next.sse;
      fit = next;
      p = trial;
      lambda = Math.max(1e-14, lambda / 3);
      if (gain <= 1e-13 * (1 + fit.sse)) {
        converged = true;
        break;
      }
    } else if ((lambda *= 8) > 1e14) break;
  }
  const [bottom, top, mid, hill] = p;
  const near = (a, b) => Math.abs(a - b) <= 1e-8 + 1e-5 * Math.abs(b);
  const inverse = solve4(fit.normal, [0, 0, 1, 0]);
  const variance = inverse ? (inverse[2] * fit.sse) / (x.length - 4) : NaN;
  const m = average(y),
    r_squared = 1 - fit.sse / sum(y.map((v) => (v - m) ** 2));
  if (
    !converged ||
    !finite(variance) ||
    variance < 0 ||
    variance > 0.25 ||
    r_squared < 0.9 ||
    p.some((v, i) => near(v, low[i]) || near(v, high[i])) ||
    x.filter((v) => v < mid).length < 2 ||
    x.filter((v) => v > mid).length < 2 ||
    top - bottom < 20 ||
    Math.min(...y) >= (bottom + top) / 2 ||
    (bottom + top) / 2 >= Math.max(...y)
  )
    return skip("weak_or_unbracketed");
  const midpoint_um = 10 ** mid;
  return {
    fit_status: "exploratory",
    bottom,
    top,
    midpoint_um,
    midpoint_se_um: Math.LN10 * midpoint_um * Math.sqrt(variance),
    hill,
    r_squared,
    rmse: Math.sqrt(fit.sse / x.length),
  };
}
