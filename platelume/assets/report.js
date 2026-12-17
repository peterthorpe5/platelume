"use strict";
// All input strings are rendered as text, escaped before use in SVG and HTML.
const D = JSON.parse(document.getElementById("study").textContent);
const $ = (id) => document.getElementById(id);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const ok = (n) => typeof n === "number" && Number.isFinite(n);
const fmt = (n, digits = 1) =>
  ok(n) ? n.toLocaleString("en-GB", { maximumFractionDigits: digits }) : "—";
const pct = (n) => (ok(n) ? fmt(n) + "%" : "—");
const nice = (s) =>
  String(s || "")
    .replaceAll("_", " ")
    .replaceAll("|", " / ");
const unique = (xs) => [...new Set(xs)];
const tagged = (s, cl = "") => `<span class="tag ${cl}">${esc(s)}</span>`;
const line = (k, v) => `<div class="line"><span>${esc(k)}</span><b>${esc(v ?? "—")}</b></div>`;
const note = (title, text, warn = false) =>
  `<div class="notice ${warn ? "warn" : ""}"><b>${esc(title)}</b><p>${esc(text)}</p></div>`;
const options = (items, active) =>
  items
    .map((s, i) => `<option value="${i}" ${i === active ? "selected" : ""}>${esc(s)}</option>`)
    .join("");
const stats = (xs) =>
  `<section class="metrics">${xs
    .map(
      ([k, v, s]) =>
        `<div class="stat"><span>${esc(k)}</span><b>${esc(v)}</b><small>${esc(s)}</small></div>`,
    )
    .join("")}</section>`;
const description = (title, sub) => `<h2>${esc(title)}</h2><p class="sub">${esc(sub)}</p>`;
const colour = ["#403976", "#4563a2", "#358baf", "#31aaab", "#7ac9a4", "#c7e492", "#f8df78"];
const ink = "#087f78",
  orange = "#c47431",
  purple = "#534596";
const roles = {
  dmso: "#13857a",
  sample: "#587ab6",
  blank: "#ecd2a4",
  positive: "#b94d35",
  control: "#9472ae",
  exclude: "#6b7384",
  unassigned: "#e1e8e8",
};
const run = D.run,
  plates = D.plate_qc,
  main = $("main");
const byPlate = new Map(plates.map((p) => [p.plate_id, []]));
D.wells.forEach((w) => byPlate.get(w.plate_id).push(w));
let plateIndex = plates.reduce((best, p, i) => (p.flagged > plates[best].flagged ? i : best), 0);
let tab = 0,
  metric = "raw",
  picked = "",
  compareIndex = 0,
  profileIndex = Math.max(
    0,
    D.curves.findIndex((c) => c.role === "sample" && c.assay === "hibit"),
  ),
  pinned = false;
const plate = () => plates[plateIndex],
  rows = () => byPlate.get(plate().plate_id);
const tabs = [
  "Plate view",
  "Compare reads",
  "Dose response",
  "PCA",
  "Wells",
  "Layout editor",
  "Methods & data",
  "Study overview",
];
const tabOrder = [0, 7, 1, 2, 3, 4, 5, 6];
function download(name, text, type = "text/tab-separated-values") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function tsv(name, records) {
  if (!records.length) return;
  const fields = Object.keys(records[0]);
  const encode = (v) => {
    if (v == null) return "";
    let value = String(v);
    if (typeof v === "string" && /^\s*[=+@-]/.test(value)) value = "'" + value;
    return /[\t\n\r"]/.test(value) ? '"' + value.replaceAll('"', '""') + '"' : value;
  };
  download(
    name + ".tsv",
    [fields, ...records.map((r) => fields.map((k) => r[k]))]
      .map((row) => row.map(encode).join("\t"))
      .join("\n") + "\n",
  );
}
function saveSVG(id) {
  const svg = $(id).cloneNode(true);
  svg.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  svg.setAttribute("width", svg.viewBox.baseVal.width * 2);
  svg.setAttribute("height", svg.viewBox.baseVal.height * 2);
  svg.setAttribute("style", "background:white;font:12px Arial,sans-serif;fill:#405961");
  svg.querySelectorAll("text").forEach((t) => t.setAttribute("fill", "#405961"));
  download(id + ".svg", new XMLSerializer().serializeToString(svg), "image/svg+xml");
}
function table(records, columns) {
  if (!records.length) return '<p class="sub">No eligible observations.</p>';
  return `<div class="scroll"><table><thead><tr>${columns.map(([k, h, , num]) => `<th class="${num ? "num" : ""}">${esc(h || k)}</th>`).join("")}</tr></thead><tbody>${records.map((r) => `<tr>${columns.map(([k, , fn, num]) => `<td class="${num ? "num" : ""}">${fn ? fn(r[k], r) : esc(r[k] ?? "—")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
const numberColumn = (k, h, d = 1) => [k, h, (v) => fmt(v, d), true];
function ramp(t) {
  const u = Math.max(0, Math.min(1, t)) * (colour.length - 1),
    lo = Math.min(colour.length - 2, Math.floor(u));
  const rgb = (c) => [1, 3, 5].map((j) => parseInt(c.slice(j, j + 2), 16));
  return (
    "rgb(" +
    rgb(colour[lo])
      .map((v, i) => Math.round(v + (rgb(colour[lo + 1])[i] - v) * (u - lo)))
      .join(",") +
    ")"
  );
}
const svgStart = (id, w, h, label) =>
  `<svg class="plot" id="${id}" role="img" aria-label="${esc(label)}" viewBox="0 0 ${w} ${h}">`;
const textAt = (x, y, text, anchor = "middle") =>
  `<text x="${x}" y="${y}" text-anchor="${anchor}">${esc(text)}</text>`;
const stroke = (x1, y1, x2, y2, c = "#dde7e7", dash = "") =>
  `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-dasharray="${dash}"/>`;
const key = (c, t) => `<span><i class="key" style="background:${c}"></i>${esc(t)}</span>`;
function axes({
  id,
  title,
  xlab,
  ylab,
  points,
  xticks,
  log = false,
  zero = false,
  diagonal = false,
  reference = false,
  paths = [],
  height = 315,
}) {
  if (!points.length)
    return note("No points to plot", "Check missing values and eligibility in the tables.");
  const xvals = points.map((p) => p.x),
    yvals = points.flatMap((p) => (ok(p.sd) ? [p.y - p.sd, p.y + p.sd] : [p.y]));
  const bounds = (arr) =>
    arr.reduce(([a, b], v) => [Math.min(a, v), Math.max(b, v)], [Infinity, -Infinity]);
  let [x0, x1] = bounds(xvals),
    [y0, y1] = bounds(yvals);
  if (zero) {
    y0 = Math.min(0, y0);
    y1 = Math.max(100, y1);
  }
  if (diagonal) {
    x0 = y0 = Math.min(x0, y0);
    x1 = y1 = Math.max(x1, y1);
  }
  const dx = (x1 - x0 || 1) * 0.06,
    dy = (y1 - y0 || 1) * 0.08;
  x0 -= dx;
  x1 += dx;
  y0 -= dy;
  y1 += dy;
  const width = 630,
    L = 70,
    R = 603,
    T = 23,
    B = height - 50;
  const X = (x) => L + ((x - x0) / (x1 - x0)) * (R - L),
    Y = (y) => B - ((y - y0) / (y1 - y0)) * (B - T);
  const tick = (v) => (Math.abs(v) >= 10000 ? fmt(v / 1000, 1) + "k" : fmt(v, 2));
  let svg = svgStart(id, width, height, title);
  for (let i = 0; i < 5; i++) {
    const v = y0 + ((y1 - y0) * i) / 4;
    svg += stroke(L, Y(v), R, Y(v)) + textAt(L - 9, Y(v) + 4, tick(v), "end");
  }
  const ticks = xticks || Array.from({ length: 6 }, (_, i) => [x0 + ((x1 - x0) * i) / 5, null]);
  for (const [v, t] of ticks) svg += textAt(X(v), B + 18, t ?? (log ? fmt(10 ** v, 5) : tick(v)));
  svg += textAt((L + R) / 2, height - 6, xlab) + textAt(L, 12, ylab, "start");
  if (reference) svg += stroke(L, Y(100), R, Y(100), "#71908a", "6 5");
  if (diagonal)
    svg += stroke(
      X(Math.max(x0, y0)),
      Y(Math.max(x0, y0)),
      X(Math.min(x1, y1)),
      Y(Math.min(x1, y1)),
      "#7c918f",
      "5 4",
    );
  for (const path of paths)
    svg += `<polyline points="${path.points.map((p) => X(p.x) + "," + Y(p.y)).join(" ")}" fill="none" stroke="${path.c}" stroke-width="${path.width || 2}" stroke-dasharray="${path.dash || ""}"/>`;
  for (const [i, p] of points.entries()) {
    if (ok(p.sd))
      svg += stroke(X(p.x), Y(Math.min(y1, p.y + p.sd)), X(p.x), Y(Math.max(y0, p.y - p.sd)), p.c);
    svg += `<circle data-point="${i}" data-tip="${esc(p.tip)}" cx="${X(p.x)}" cy="${Y(p.y)}" r="${p.r || 4}" fill="${p.c || ink}" fill-opacity="${p.alpha || 0.88}" stroke="#fff" stroke-width=".8"/>`;
  }
  return svg + "</svg>";
}
function signalUnit(p = plate()) {
  return p.assay === "hibit" ? "RLU" : "reader units";
}
function showWell(w, lock = false) {
  if (lock) {
    pinned = true;
    picked = w.well;
  }
  const annotation = [w.compound, w.dose_um != null ? fmt(w.dose_um, 6) + " µM" : ""]
    .filter(Boolean)
    .join("  /  ");
  $("inspect").innerHTML =
    `<div class="row"><div class="kicker">${pinned ? "Pinned well" : "Well detail"}</div>
       <button id="resetWell">${pinned ? "Unpin" : "Pin"}</button></div>
       <div class="row"><h2>${esc(w.well)}</h2><b>${fmt(w.raw, 3)} <small>${signalUnit()}</small></b></div>
       ${line("Plate position", w.block)}${line("Assignment", annotation || w.role)}
       ${line("Signal / DMSO", pct(w.pct_dmso))}${line("Robust z, raw", fmt(w.raw_robust_z, 2))}
       ${line("Source cell", w.cell || "Absent")}${line("QC", nice(w.flags) || "No flags")}`;
  const index = D.curves.findIndex((c) => subset(w, c));
  if (index >= 0) {
    const open = document.createElement("button");
    open.id = "wellCurve";
    open.textContent = "View dose profile →";
    open.onclick = () => {
      profileIndex = index;
      switchTab(2);
    };
    $("inspect").append(open);
  }
  $("resetWell").onclick = () => {
    pinned = !pinned;
    picked = w.well;
    showWell(w);
  };
  document.querySelectorAll("#map .active").forEach((el) => el.classList.remove("active"));
  document.querySelector(`#map [data-well="${w.well}"]`)?.classList.add("active");
}
function mapCard(p, data) {
  const cols = p.size === 384 ? 24 : 12,
    nr = p.size / cols,
    step = 700 / cols;
  const limits = plates.filter((q) => q.assay === p.assay && q.minimum != null);
  let low = metric === "raw" ? Math.min(...limits.map((q) => q.minimum)) || 0 : 0;
  let high = metric === "raw" ? Math.max(...limits.map((q) => q.maximum)) || 1 : 150;
  if (!limits.length) {
    low = 0;
    high = 1;
  }
  const layout = metric === "role";
  let svg = svgStart("map", 754, step * nr + 38, "Physical plate heatmap");
  for (let i = 0; i < cols; i++) svg += textAt(36 + (i + 0.5) * step, 19, i + 1);
  for (let i = 0; i < nr; i++)
    svg += textAt(17, 28 + (i + 0.5) * step + 4, String.fromCharCode(65 + i));
  for (const [i, w] of data.entries()) {
    const value = w[metric],
      cx = 36 + ((i % cols) + 0.5) * step,
      cy = 28 + (Math.floor(i / cols) + 0.5) * step;
    const fill = layout
      ? roles[w.role]
      : ok(value)
        ? ramp((value - low) / (high - low || 1))
        : "#dfe5e9";
    const tip = [
      w.well + "   " + fmt(w.raw, 3) + " " + signalUnit(),
      w.compound || w.role,
      w.dose_um ? String(w.dose_um) + " µM" : "",
      pct(w.pct_dmso) + " DMSO",
      nice(w.flags),
    ]
      .filter(Boolean)
      .join("\n");
    svg += `<circle data-well="${w.well}" data-tip="${esc(tip)}" aria-label="${esc(tip)}" cx="${cx}" cy="${cy}" r="${step * 0.414}" fill="${fill}" stroke="${w.flags ? "#ac4327" : "#ffffff"}" stroke-width="${w.flags ? 2.2 : 0.6}"/>`;
    if (!ok(w.raw))
      svg += `<path pointer-events="none" d="M${cx - 5} ${cy - 5}l10 10m0 -10l-10 10" stroke="#42565a"/>`;
  }
  svg += "</svg>";
  const legend = layout
    ? unique(data.map((w) => w.role))
        .map((r) => key(roles[r], r))
        .join("")
    : `<span>${fmt(low)}</span><div class="ramp" style="background:linear-gradient(90deg,${colour.join(",")})"></div>
        <span>${fmt(high)}${metric === "raw" ? " " + signalUnit() : "%+"}</span>`;
  return `<article class="panel"><div class="row"><h2>Well map</h2><div class="seg">
    ${[
      ["raw", "Raw " + signalUnit()],
      ["pct_dmso", "% DMSO"],
      ["role", "Layout"],
    ]
      .map(
        ([k, label]) =>
          `<button data-metric="${k}" aria-pressed="${metric === k}" ${k === "pct_dmso" && !p.denominator ? "disabled" : ""}>${label}</button>`,
      )
      .join("")}</div></div>
    <p class="sub">Hover to inspect a well. Click to pin or use the arrow keys. ${metric === "raw" ? "The colour scale is shared across reads of this assay." : layout ? "Colours show the roles in the supplied map." : "Colours span 0–150%. Values retain their full range."}</p>
    ${svg}<div class="legend">${legend}<span><i class="key outline"></i>QC flag</span></div>
    <div class="row separate"><small>${nr} rows × ${cols} columns</small><button id="svgMap">Save map as SVG ↓</button></div></article>`;
}
function spatialPlot(axis) {
  const data = D.spatial.filter((r) => r.plate_id === plate().plate_id && r.axis === axis);
  const pts = data
    .map((r, i) => ({
      x: i + 1,
      y: r.median,
      tip: `${axis} ${r.position}   ${fmt(r.median)} ${signalUnit()}`,
    }))
    .filter((p) => ok(p.y));
  const ticks = data.map((r, i) => [i + 1, r.position]);
  return axes({
    id: "spatial" + axis,
    title: axis + " median",
    xlab: axis === "row" ? "Row" : "Column",
    ylab: "Median " + signalUnit(),
    points: pts,
    xticks: ticks,
    paths: [{ points: pts, c: ink }],
    height: 224,
  });
}
function plateView() {
  const p = plate(),
    data = rows(),
    flagged = data.filter((w) => w.flags);
  const raw = !p.denominator;
  if (raw && metric === "pct_dmso") metric = "raw";
  const low = flagged.filter((w) => w.flags.includes("near_floor"));
  const warning = raw
    ? note(
        p.dmso_expected ? "Normalisation withheld" : "Raw signal only",
        p.dmso_expected
          ? "Review the mapped DMSO wells and minimum count. No ratios were calculated for this read."
          : "DMSO wells have not been identified. Confirm the layout before interpreting compound effects.",
        true,
      )
    : "";
  const q = stats([
    ["Valid readings", fmt(p.n) + " / " + p.size, "Physical wells"],
    ["Median signal", fmt(p.median), signalUnit()],
    ["Edge shift", pct(p.edge_shift_pct), "Against interior median"],
    ["Flagged wells", p.flagged, low.length + " near the floor"],
    [
      raw ? "DMSO wells" : "DMSO CV",
      raw ? p.dmso_n : pct(p.dmso_cv_pct),
      raw ? "Valid controls" : p.dmso_n + " valid controls",
    ],
  ]);
  const changes = D.protocols.filter((a) => a.plate_id === p.plate_id);
  const checks = changes.filter((a) => a.differs || a.varies);
  main.innerHTML =
    q +
    `<div class="grid"><div>${mapCard(p, data)}</div><aside>
        <article class="panel" id="inspect"></article><article class="panel">
        <div class="row"><h2>Review notes</h2>${tagged(p.status, p.status === "ready" ? "" : "warn")}</div>
        <div style="margin-top:12px">${warning}</div>
        ${
          low.length
            ? `<p><b>${low.length} readings below ${pct(run.policy.low_fraction * 100)} of the plate median</b></p>
        <p class="sub">${fmt(Math.min(...low.map((w) => w.raw)))}–${fmt(Math.max(...low.map((w) => w.raw)))} ${signalUnit()}. Confirm well contents before excluding any values.</p>`
            : ""
        }
        <div class="pills">${[...low, ...flagged.filter((w) => !low.includes(w))]
          .slice(0, 24)
          .map((w) => `<button data-select="${w.well}">${w.well}</button>`)
          .join("")}</div>
        <p class="sub">${esc(p.warnings || "No thresholds exceeded.")}</p>
        ${!raw ? line("Mean DMSO", fmt(p.dmso_mean) + " " + signalUnit()) + line("Z′", fmt(p.z_prime, 3)) : ""}
        <button class="separate" id="seeFlags" style="padding:7px 12px">Review flagged wells</button></article></aside></div>
        <article class="panel">${description("Acquisitions", "Select a read to inspect its map. Flags are advisory and retain the original values.")}
        ${table(plates, [["plate_id", "Read", (v) => `<button data-plate="${plates.findIndex((a) => a.plate_id === v)}">${esc(v)}</button>`], ["assay", "Assay"], ["cell_line", "Cell line"], ["repeat_type", "Repeat", (v) => esc(nice(v) || "Unspecified")], ["randomised", "Randomised"], ["test_id", "Test"], ["time", "Time"], numberColumn("n", "Valid"), numberColumn("minimum", "Min"), numberColumn("median", "Median"), numberColumn("maximum", "Max"), numberColumn("flagged", "Flagged"), numberColumn("dmso_mean", "DMSO mean"), numberColumn("z_prime", "Z′", 3), ["status", "Status"]])}</article>
        <article class="panel">${description("Spatial patterns", "Row and column medians include all numeric readings. Position and dose can coincide, so no spatial correction is applied.")}
        <div class="duo"><div>${spatialPlot("row")}</div><div>${spatialPlot("column")}</div></div></article>
        <article class="panel">${description("Reader settings", p.sheet + " · " + (p.date || "Date unavailable") + " " + p.time + " · " + (checks.length ? checks.length + " settings differ across reads or from the reference." : changes.length ? "No differences detected in the compared fields." : "No embedded protocol available."))}
        ${checks.length ? protocolTable(checks) : ""}<details><summary>All recorded settings</summary>${protocolTable(changes)}</details></article>`;
  $("svgMap").onclick = () => saveSVG("map");
  $("seeFlags").onclick = () => switchTab(4, true);
  main.querySelectorAll("[data-metric]").forEach(
    (b) =>
      (b.onclick = () => {
        metric = b.dataset.metric;
        plateView();
      }),
  );
  main
    .querySelectorAll("[data-plate]")
    .forEach((b) => (b.onclick = () => choosePlate(+b.dataset.plate)));
  const findWell = (id) => data.find((w) => w.well === id);
  main
    .querySelectorAll("[data-select]")
    .forEach((b) => (b.onclick = () => showWell(findWell(b.dataset.select), true)));
  $("map").onmouseover = (e) => {
    if (!pinned && e.target.dataset.well) showWell(findWell(e.target.dataset.well));
  };
  $("map").onclick = (e) => {
    if (e.target.dataset.well) showWell(findWell(e.target.dataset.well), true);
  };
  const initial = findWell(picked) || low[0] || flagged[0] || data[0];
  showWell(initial);
  $("map").setAttribute("tabindex", "0");
  $("map").onkeydown = (e) => {
    const width = p.size === 384 ? 24 : 12;
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -width, ArrowDown: width }[e.key];
    if (!step) return;
    e.preventDefault();
    const i = data.indexOf(findWell(picked) || initial);
    const w = data[i + step];
    if (w && (Math.abs(step) !== 1 || w.row === data[i].row)) showWell(w, true);
  };
}
function protocolTable(data) {
  return table(data, [
    ["setting", "Setting"],
    ["recorded", "Recorded"],
    ["reference", "Reference"],
    ["differs", "Vs reference", (d) => (d ? tagged("Different", "warn") : "—")],
    ["varies", "Across reads", (v) => (v ? "Varies" : "—")],
  ]);
}
function compareView() {
  const comparisons = D.agreement.filter((r) => r.match === "address");
  if (!comparisons.length) {
    main.innerHTML = note(
      "No compatible pair",
      "Load two reads with the same assay, plate size and at least one common measured well.",
    );
    return;
  }
  const c = comparisons[compareIndex];
  const unit = signalUnit(plates.find((p) => p.plate_id === c.first));
  const other = new Map(byPlate.get(c.second).map((w) => [w.well, w]));
  const pairs = byPlate
    .get(c.first)
    .map((w) => [w, other.get(w.well)])
    .filter((pair) => pair.every((w) => ok(w.raw) && w.role !== "exclude"));
  const pts = pairs.map(([a, b]) => ({
    x: a.raw,
    y: b.raw,
    c: a.flags || b.flags ? orange : ink,
    r: a.flags || b.flags ? 5 : 3.6,
    alpha: 0.74,
    tip: `${a.well}\nFirst    ${fmt(a.raw)} ${unit}\nSecond    ${fmt(b.raw)} ${unit}`,
  }));
  const diff = pairs
    .map(([a, b]) => ({
      well: a.well,
      a: a.raw,
      b: b.raw,
      change: b.raw - a.raw,
      ratio: a.raw > 0 ? (100 * b.raw) / a.raw : null,
    }))
    .sort((a, b) => Math.abs(b.change) - Math.abs(a.change));
  main.innerHTML =
    `<div class="panel">${description("Raw signal at shared positions", "Coordinates match physical wells. Check the design before treating these reads as replicates.")}
    <div class="toolbar"><div><label for="comparison">First read / second read</label><select id="comparison">${options(
      comparisons.map((x) => x.first + " / " + x.second),
      compareIndex,
    )}</select></div><button id="saveCompare">Save plot ↓</button></div></div>` +
    stats([
      ["Paired wells", c.n, "Numeric readings"],
      ["Pearson r", fmt(c.pearson, 3), "Linear association"],
      ["Spearman ρ", fmt(c.spearman, 3), "Rank association"],
      ["Median change", fmt(c.median_delta), "Second − first, " + unit],
      ["Lower in second", diff.filter((r) => r.change < 0).length, "Well count"],
    ]) +
    `<div class="grid"><article class="panel">${description("Read agreement", "The dashed line marks equal readings. Hover for both values or click to inspect the second read.")}
    ${axes({ id: "scatter", title: "Raw agreement", xlab: "First read (" + unit + ")", ylab: "Second read (" + unit + ")", points: pts, diagonal: true, height: 425 })}
    <div class="legend">${key(ink, "No flags") + key(orange, "Flag on either read")}</div></article>
    <article class="panel">${description("Largest changes", "Sorted by absolute difference in " + unit + ".")}
    ${table(diff.slice(0, 10), [["well", "Well"], numberColumn("a", "First"), numberColumn("b", "Second"), numberColumn("change", "Change")])}
    <button class="separate" id="saveDiff">Export differences ↓</button></article></div>
    <article class="panel">${description("All comparisons", "Address comparisons use raw signal. Treatment comparisons use median % DMSO by compound and dose within a group.")}
    ${table(D.agreement.slice(0, 500), [["first", "First"], ["second", "Second"], ["match", "Match"], numberColumn("n", "Pairs"), numberColumn("pearson", "Pearson", 3), numberColumn("spearman", "Spearman", 3), numberColumn("median_delta", "Median change")])}
    ${D.agreement.length > 500 ? "Showing the first 500 comparisons. Export the full table from Methods & data." : ""}</article>`;
  $("scatter").onclick = (e) => {
    const i = e.target.dataset.point;
    if (i === undefined) return;
    plateIndex = plates.findIndex((p) => p.plate_id === c.second);
    picked = pairs[i][1].well;
    pinned = true;
    switchTab(0);
  };
  $("comparison").onchange = (e) => {
    compareIndex = Number(e.target.value);
    compareView();
  };
  $("saveCompare").onclick = () => saveSVG("scatter");
  $("saveDiff").onclick = () => tsv("differences", diff);
}
function subset(r, c) {
  return (
    r.group === c.group && r.assay === c.assay && r.compound === c.compound && r.role === c.role
  );
}
function profileView() {
  if (!D.curves.length) {
    main.innerHTML =
      note(
        "Dose profiles need a confirmed map",
        "Supply the DMSO wells, compound identities and concentrations in µM. Raw signal remains available in Plate view and Wells.",
      ) +
      `<article class="panel copy"><h2>Working with the three-dose screen</h2>
        <p>For example, a three-dose design can compare observed responses at 2.5, 5 and 10 µM. Three concentrations do not support a four-parameter fit. A fall in luminescence alone cannot distinguish target loss from a change in viable cell number.</p>
        <button id="getMap">Export current map ↓</button></article>`;
    $("getMap").onclick = () => exportMap();
    return;
  }
  const c = D.curves[profileIndex];
  const data = D.doses.filter((r) => subset(r, c)).sort((a, b) => a.dose_um - b.dose_um);
  const levels = data.map((r) => r.dose_um);
  const pts = data
    .filter((r) => ok(r.pct_dmso))
    .map((r) => ({
      x: Math.log10(r.dose_um),
      y: r.pct_dmso,
      sd: r.sd,
      c: ink,
      r: 5,
      tip: `${r.dose_um} µM   ${pct(r.pct_dmso)}\n${r.units_valid} units   ${r.valid_wells} wells\n${nice(r.pair_status)}`,
    }));
  const paired = D.paired.filter(
    (r) => r.group === c.group && r.compound === c.compound && r.role === c.role,
  );
  const viability =
    c.assay === "hibit"
      ? paired
          .filter((r) => ok(r.viability_pct) && ok(r.hibit_pct))
          .map((r) => ({
            x: Math.log10(r.dose_um),
            y: r.viability_pct,
            c: orange,
            r: 3.6,
            tip: `${r.pair}   ${r.dose_um} µM\nViability signal   ${pct(r.viability_pct)}`,
          }))
      : [];
  const paths = [];
  if (c.midpoint_um != null) {
    const fitted = Array.from({ length: 140 }, (_, i) => {
      const x = pts[0].x + ((pts.at(-1).x - pts[0].x) * i) / 139;
      return { x, y: c.bottom + (c.top - c.bottom) / (1 + (10 ** x / c.midpoint_um) ** c.hill) };
    });
    paths.push({ points: fitted, c: purple, width: 2.5 });
  } else paths.push({ points: pts, c: ink, dash: "4 3" });
  const alert = c.pair_status.includes("low_viability_signal");
  const label = (t) => t.group + " / " + t.assay + " / " + t.compound + " (" + t.role + ")";
  const status =
    c.pair_status === "paired"
      ? "Matched viability is available. Review individual pairs below."
      : "Viability is incomplete or absent for this series.";
  const series = pts.concat(viability);
  const ticks = levels
    .filter(
      (d, i) => i % Math.ceil(levels.length / 9) === 0 && pts.some((p) => p.x === Math.log10(d)),
    )
    .map((v) => [Math.log10(v), v]);
  main.innerHTML =
    `<section class="panel">${description("Concentration profiles", "Technical wells are summarised within unit. Each unit contributes one value per concentration.")}
    <div class="toolbar"><div><label for="curve">Group / assay / compound</label><select id="curve">${options(D.curves.map(label), profileIndex)}</select></div>
    <button id="nextCurve">Next compound →</button><button id="curveExport">Export series ↓</button></div></section>` +
    (c.assay === "hibit"
      ? note(
          alert ? "Low paired viability signal" : "Viability context",
          alert
            ? `At least one matched viability reading is below ${run.policy.viability_floor}% of its own DMSO mean. Interpret the HiBiT response cautiously.`
            : status,
          alert,
        )
      : "") +
    `<div class="grid"><section class="panel">${description(c.compound + "  /  " + c.assay, "Signal relative to the plate DMSO mean. Vertical bars show between-unit SD where available.")}
    ${axes({ id: "response", title: "Dose curve", points: series, paths, xlab: "Concentration (µM, log scale)", ylab: "% DMSO", xticks: ticks, zero: true, reference: true, height: 365 })}
    <div class="legend">${key(ink, "Observed mean")}${viability.length ? key(orange, "Individual viability pairs") : ""}${c.midpoint_um ? key(purple, "4PL fit") : ""}</div>
    ${series.length ? '<button id="saveCurve">Save plot ↓</button>' : ""}</section>
    <aside><section class="panel"><h2>Observed profile</h2>
    ${line("Doses available", c.doses_valid + " / " + c.doses_total)}${line("Minimum signal", pct(c.minimum_pct))}
    ${line("Dose at minimum (µM)", fmt(c.trough_um, 6))}${line("Mean over log dose", pct(c.log_area_mean_pct))}
    ${line("Rebound (pp)", fmt(c.rebound_pp))}${line("Spearman ρ", fmt(c.spearman, 3))}
    <h3 class="separate">Four-parameter model</h3>${tagged(nice(c.fit_status), c.midpoint_um ? "" : "warn")}
    ${line("Relative midpoint (µM)", fmt(c.midpoint_um, 5))}${line("Fit SE (µM)", fmt(c.midpoint_se_um, 5))}${line("R²", fmt(c.r_squared, 4))}
    <p class="sub">The midpoint is halfway between fitted plateaux. It does not establish degradation or a 50% loss of signal.</p></section></aside></div>
    <section class="panel"><h2>Observed concentrations</h2>${table(data, [numberColumn("dose_um", "µM", 6), numberColumn("pct_dmso", "% DMSO"), numberColumn("sd", "SD"), numberColumn("units_valid", "Units"), numberColumn("valid_wells", "Wells"), numberColumn("flagged_wells", "Flags"), ["pair_status", "Viability", (v) => esc(nice(v))]])}
    <details><summary>Matched observations</summary>${table(paired, [["pair", "Pair"], ["unit", "Unit"], numberColumn("dose_um", "µM", 6), numberColumn("hibit_pct", "HiBiT %"), numberColumn("viability_pct", "Viability %"), ["status", "Status", (v) => esc(nice(v))]])}</details></section>
    <section class="panel"><h2>Profiles in this group and assay</h2>${table(
      D.curves.filter((r) => r.group === c.group && r.assay === c.assay),
      [
        [
          "compound",
          "Compound",
          (v, r) => `<button data-curve="${D.curves.indexOf(r)}">${esc(v)}</button>`,
        ],
        ["role", "Role"],
        numberColumn("doses_valid", "Doses"),
        numberColumn("minimum_pct", "Min %"),
        numberColumn("log_area_mean_pct", "Mean over log dose"),
        numberColumn("midpoint_um", "Midpoint (µM)", 4),
        ["fit_status", "Fit", (v) => esc(nice(v))],
        ["pair_status", "Viability", (v) => esc(nice(v))],
      ],
    )}</section>`;
  $("curve").onchange = (e) => {
    profileIndex = +e.target.value;
    profileView();
  };
  $("nextCurve").onclick = () => {
    profileIndex = (profileIndex + 1) % D.curves.length;
    profileView();
  };
  $("curveExport").onclick = () => tsv("profile", data);
  if ($("saveCurve")) $("saveCurve").onclick = () => saveSVG("response");
  main.querySelectorAll("[data-curve]").forEach(
    (b) =>
      (b.onclick = () => {
        profileIndex = +b.dataset.curve;
        switchTab(2);
      }),
  );
}
let pcaIndex = 0;
function pcaView() {
  if (!D.pca_audit.length) {
    main.innerHTML =
      note(
        "PCA needs compound profiles",
        "Provide a map with at least three compounds measured across at least two varying doses and a valid DMSO reference. A raw well supplies only one measurement.",
      ) +
      `<article class="panel copy">${description("What will be plotted", "Each point represents a compound. The features are its DMSO-normalised responses at the common doses. Missing profiles are reported, with no imputation.")}</article>`;
    return;
  }
  const info = D.pca_audit[pcaIndex];
  const match = (r) => info.group === r.group && info.assay === r.assay;
  const data = D.pca_scores.filter(match),
    loadings = D.pca_loadings.filter(match);
  const pts = data.map((r) => ({
    x: r.pc1,
    y: r.pc2,
    c: ramp(r.mean_pct / 120),
    r: 6,
    tip: `${r.compound}   ${pct(r.mean_pct)} mean\nPC1  ${fmt(r.pc1, 3)}    PC2  ${fmt(r.pc2, 3)}`,
  }));
  main.innerHTML =
    `<section class="panel">${description("Principal component analysis", "Each point is a compound. Click a point to open its concentration profile.")}
    <div class="toolbar"><div><label for="pcaGroup">Group / assay</label><select id="pcaGroup">${options(
      D.pca_audit.map((r) => r.group + " / " + r.assay),
      pcaIndex,
    )}</select></div>
    ${data.length ? '<button id="pcaExport">Export scores ↓</button><button id="pcaSvg">Save plot ↓</button>' : ""}</div></section>` +
    (data.length
      ? `<div class="grid"><section class="panel"><h2>Compound scores</h2>
      ${axes({ id: "pca", title: "PCA", points: pts, xlab: "PC1 (" + pct(info.pc1_pct) + ")", ylab: "PC2 (" + pct(info.pc2_pct) + ")", height: 408 })}
      <div class="legend">0% <div class="ramp" style="background:linear-gradient(90deg,${colour.join(",")})"></div>120%+ mean signal</div></section>
      <section class="panel">${description("Dose loadings", "Weights of the standardised features. Axis signs are arbitrary.")}
      ${table(loadings, [numberColumn("dose_um", "µM", 6), numberColumn("pc1", "PC1", 3), numberColumn("pc2", "PC2", 3)])}
      <p class="sub">Interpret separation alongside plate position, viability and the original dose profiles.</p></section></div>`
      : note("PCA unavailable", nice(info.status))) +
    `<section class="panel">${description("Profile eligibility", "Every dose is required. Constant features are omitted.")}
      ${table(D.pca_audit, [["group", "Group"], ["assay", "Assay"], numberColumn("complete", "Complete"), numberColumn("variable_doses", "Variable doses"), ["excluded", "Excluded"], ["status", "Status", (v) => esc(nice(v))]])}</section>`;
  $("pcaGroup").onchange = (e) => {
    pcaIndex = +e.target.value;
    pcaView();
  };
  if (data.length) {
    $("pcaExport").onclick = () => tsv("scores", data);
    $("pcaSvg").onclick = () => saveSVG("pca");
    $("pca").onclick = (e) => {
      const r = data[e.target.dataset.point];
      if (!r) return;
      profileIndex = D.curves.findIndex(
        (t) => match(t) && t.role === "sample" && t.compound === r.compound,
      );
      switchTab(2);
    };
  }
}
// Draft maps are isolated from the analysed tables. Reanalysis is always explicit.
const drafts = new Map();
const mapFields = ({ well, role, compound, dose_um, source_plate, source_well, well_note }) => ({
  well,
  role,
  compound,
  dose_um,
  source_plate,
  source_well,
  well_note,
});
function editorView() {
  const p = plate(),
    cols = p.size === 384 ? 24 : 12,
    nr = p.size / cols,
    step = 700 / cols;
  if (!drafts.has(p.plate_id)) drafts.set(p.plate_id, { map: rows().map(mapFields), history: [] });
  const draft = drafts.get(p.plate_id);
  let selected = new Set(),
    anchor = "";
  const roleList = Object.keys(roles);
  main.innerHTML =
    note(
      "Draft layout for " + p.plate_id,
      "Only use confirmed well identities. Download the TSV before closing this page. Draft edits leave the original report unchanged.",
    ) +
    `<div class="grid"><article class="panel"><div class="row"><h2>Destination plate</h2><button id="undo">Undo assignment</button></div>
        <p class="sub">Click a well and Shift-click another to select a rectangle. You can also enter ranges in the form.</p>
        <div id="draftGrid"></div><div class="legend">${roleList.map((k) => key(roles[k], k)).join("")}</div>
        <div class="row separate"><span id="mapSummary"></span><button class="primary" id="draftExport">Download layout TSV ↓</button></div></article>
        <aside><article class="panel"><h2>Assign wells</h2><form id="assign" class="mapForm">
        <label for="range">Destination wells</label><input id="range" placeholder="A1:H1 B2 B3" required autocomplete="off">
        <label for="role">Role</label><select id="role">${roleList.map((k) => `<option>${k}</option>`).join("")}</select>
        <div id="compoundInfo"><label for="compoundName">Compound ID from your records</label>
        <input id="compoundName" aria-label="Compound ID" placeholder="Compound ID">
        <label for="dose">Dose (µM)</label><input type="number" min="0" step="any" id="dose" placeholder="Positive concentration">
        <label for="source">Source plate (optional)</label><input id="source"></div>
        <label for="reason">Well note (optional)</label><input id="reason">
        <p class="sub" id="previewSelection" role="status"></p>
        <button class="primary" id="applyRole" type="submit">Apply assignment</button></form></article>
        <article class="panel copy"><h3>Use the downloaded map</h3>
        <p>For a shared map, pass the file to <code>--layout</code>. For different designs, set <code>layout</code> in the relevant study row and clear <code>map_sheet</code>.</p>
        <p>Assign one compound and dose at a time. A source coordinate can be used as the compound ID only when your records define it that way.</p></article></aside></div>`;
  function paint() {
    let svg = svgStart("editPlate", 754, step * nr + 38, "Editable destination plate");
    for (let i = 0; i < cols; i++) svg += textAt(36 + (i + 0.5) * step, 19, i + 1);
    for (let i = 0; i < nr; i++)
      svg += textAt(17, 28 + (i + 0.5) * step + 4, String.fromCharCode(65 + i));
    for (const [i, w] of draft.map.entries()) {
      const cx = 36 + ((i % cols) + 0.5) * step,
        cy = 28 + (Math.floor(i / cols) + 0.5) * step;
      const tip = [w.well, w.role, w.compound, ok(w.dose_um) ? w.dose_um + " µM" : ""]
        .filter(Boolean)
        .join("   ");
      svg += `<circle data-address="${w.well}" data-tip="${esc(tip)}" cx="${cx}" cy="${cy}" r="${step * 0.4}" fill="${roles[w.role]}" stroke="${selected.has(w.well) ? "#123541" : "#fff"}" stroke-width="2.4"/>`;
    }
    $("draftGrid").innerHTML = svg + "</svg>";
    const dmso = draft.map.filter((w) => w.role === "dmso").length;
    $("mapSummary").textContent =
      `${dmso} DMSO wells   /   ${draft.map.filter((w) => w.role === "unassigned").length} unassigned`;
    $("undo").disabled = draft.history.length === 0;
  }
  function updateSelection() {
    const entries = $("range").value.trim().toUpperCase().split(/\s+/);
    const chosen = new Set();
    for (const entry of entries) {
      const ends = entry.split(":");
      const ids = ends.map((v) => draft.map.findIndex((w) => w.well === v));
      if (ends.length > 2 || ids.some((i) => i < 0)) {
        chosen.clear();
        break;
      }
      const a = ids[0],
        b = ids.at(-1);
      for (let r = Math.floor(Math.min(a, b) / cols); r <= Math.floor(Math.max(a, b) / cols); r++) {
        for (let c = Math.min(a % cols, b % cols); c <= Math.max(a % cols, b % cols); c++)
          chosen.add(draft.map[r * cols + c].well);
      }
    }
    selected = chosen;
    $("previewSelection").textContent = chosen.size
      ? `${chosen.size} wells selected. Existing assignments in this range will be replaced.`
      : "Enter one or more valid wells or ranges, separated by spaces.";
    $("applyRole").disabled = !chosen.size;
    paint();
  }
  function updateRole() {
    $("compoundInfo").hidden = !["control", "sample", "positive"].includes($("role").value);
  }
  $("draftGrid").onclick = (e) => {
    const w = e.target.dataset.address;
    if (!w) return;
    if (!anchor || !e.shiftKey) anchor = w;
    $("range").value = anchor === w ? w : anchor + ":" + w;
    updateSelection();
  };
  $("range").oninput = updateSelection;
  $("role").onchange = updateRole;
  $("assign").onsubmit = (e) => {
    e.preventDefault();
    if (!selected.size) return;
    const role = $("role").value;
    const needs = !$("compoundInfo").hidden;
    const dose = needs && $("dose").value !== "" ? Number($("dose").value) : null;
    const name = $("compoundName").value.trim();
    if (
      needs &&
      (!name || /^[=+@-]|^(dmso|unknown|tbc|tbd|n\/?a|nan|none|unassigned|\?)$/i.test(name))
    ) {
      $("previewSelection").textContent = "Enter a valid compound ID.";
      return;
    }
    if ((needs && !(dose > 0)) || (dose !== null && (!ok(dose) || dose > 1e12))) {
      $("previewSelection").textContent = "Enter a valid positive dose in µM.";
      return;
    }
    draft.history.push(draft.map);
    draft.map = draft.map.map((w) => {
      if (!selected.has(w.well)) return w;
      return {
        well: w.well,
        role,
        compound: needs ? name : role === "dmso" ? "DMSO" : "",
        dose_um: dose,
        source_plate: needs ? $("source").value.trim() : "",
        source_well: needs && name === w.compound ? w.source_well : "",
        well_note: $("reason").value.trim(),
      };
    });
    const count = selected.size;
    $("range").value = "";
    anchor = "";
    updateSelection();
    $("previewSelection").textContent = `Assigned ${role} to ${count} wells.`;
  };
  $("undo").onclick = () => {
    draft.map = draft.history.pop();
    updateSelection();
  };
  $("draftExport").onclick = () => tsv("layout_" + (plateIndex + 1), draft.map);
  updateRole();
  updateSelection();
}
function exportMap() {
  tsv("layout", rows().map(mapFields));
}
function wellsView(onlyFlags = false) {
  main.innerHTML = `<article class="panel">${description("Well records", "Select a well to locate it on the physical plate. Exports include all filtered rows.")}
    <div class="toolbar"><div><label for="find">Find a well or compound</label><input type="search" id="find" placeholder="A21, DMSO or flag"></div>
    <div><label for="scope">Acquisition</label><select id="scope">${options(["All reads", ...plates.map((p) => p.plate_id)], plateIndex + 1)}</select></div>
    <div><label for="filter">Show</label><select id="filter">${options(["All wells", "Flagged", "Near floor", "Missing or invalid", "DMSO only", "Low viability"], onlyFlags ? 1 : 0)}</select></div>
    <button id="filteredExport">Export selection ↓</button></div>
    <div id="results"></div>
    <div class="row separate"><small id="count"></small><div><button id="back">Previous</button> <button id="forward">Next</button></div></div></article>`;
  let page = 0,
    sortKey = "",
    direction = 1;
  const fields = [
    ["plate_id", "Read"],
    ["well", "Well"],
    ["role", "Role"],
    ["compound", "Compound"],
    ["dose_um", "µM"],
    ["raw", "Raw signal"],
    ["pct_dmso", "% DMSO"],
    ["reduction_pct", "Reduction %"],
    ["raw_robust_z", "Raw z"],
    ["flags", "QC"],
    ["pair_status", "Pairing"],
    ["cell", "Cell"],
    ["source_plate", "Source plate"],
    ["source_well", "Source well"],
    ["well_note", "Notes"],
  ];
  function update() {
    const scope = Number($("scope").value),
      filter = +$("filter").value,
      term = $("find").value.toLowerCase().trim();
    const base = scope ? byPlate.get(plates[scope - 1].plate_id) : D.wells;
    const data = base.filter(
      (r) =>
        (!term || [r.well, r.compound, r.role, r.flags].join(" ").toLowerCase().includes(term)) &&
        [
          true,
          !!r.flags,
          r.flags.includes("near_floor"),
          r.raw == null,
          r.role === "dmso",
          r.pair_status === "low_viability_signal",
        ][filter],
    );
    if (sortKey)
      data.sort((a, b) => {
        const x = a[sortKey],
          y = b[sortKey];
        if (x == null || y == null) return (x == null) - (y == null);
        return (
          direction * (ok(x) ? x - y : String(x).localeCompare(String(y), "en", { numeric: true }))
        );
      });
    const offset = page * 100,
      subset = data.slice(offset, offset + 100);
    $("results").innerHTML = table(
      subset,
      fields.map(([k, h]) => [
        k,
        h,
        (v, r) =>
          k === "well"
            ? `<button data-row="${subset.indexOf(r)}">${esc(v)}</button>`
            : ok(v)
              ? fmt(v, k === "dose_um" ? 6 : 3)
              : esc(["flags", "pair_status"].includes(k) ? nice(v) : v),
      ]),
    );
    $("results")
      .querySelectorAll("th")
      .forEach((th, i) => {
        const key = fields[i][0];
        th.innerHTML = `<button>${esc(fields[i][1])} ${key === sortKey ? (direction === 1 ? "↑" : "↓") : "↕"}</button>`;
        th.firstElementChild.onclick = () => {
          direction = key === sortKey ? -direction : 1;
          sortKey = key;
          page = 0;
          update();
        };
      });
    $("results")
      .querySelectorAll("[data-row]")
      .forEach(
        (b) =>
          (b.onclick = () => {
            const r = subset[b.dataset.row];
            picked = r.well;
            pinned = true;
            plateIndex = plates.findIndex((p) => p.plate_id === r.plate_id);
            switchTab(0);
          }),
      );
    $("count").textContent =
      `${data.length ? offset + 1 : 0}–${offset + subset.length} of ${fmt(data.length)} wells`;
    $("back").disabled = !page;
    $("forward").disabled = offset + 100 >= data.length;
    $("filteredExport").disabled = !data.length;
    $("filteredExport").onclick = () => tsv("wells_filtered", data);
  }
  $("back").onclick = () => {
    page--;
    update();
  };
  $("forward").onclick = () => {
    page++;
    update();
  };
  for (const id of ["scope", "filter", "find"])
    $(id).oninput = () => {
      page = 0;
      update();
    };
  update();
}

let overviewIndex = 0;
function overviewView() {
  const conditions = Array.from(
    new Map(D.doses.map((d) => [JSON.stringify([d.group, d.assay]), d])).values(),
  );
  const condition = conditions[overviewIndex];
  const profiles = D.curves.filter(
    (c) => c.group === condition?.group && c.assay === condition?.assay,
  );
  const series = D.doses.filter(
    (d) => d.group === condition?.group && d.assay === condition?.assay,
  );
  const levels = unique(series.map((d) => d.dose_um)).sort((a, b) => a - b);
  const points = new Map(series.map((d) => [JSON.stringify([d.compound, d.role, d.dose_um]), d]));
  const lookup = (c, dose) => points.get(JSON.stringify([c.compound, c.role, dose]));
  const lowCount = D.paired.filter((r) => r.status === "low_viability_signal").length;
  main.innerHTML =
    stats([
      [
        "Acquisitions",
        plates.length,
        plates.filter((p) => p.status === "review").length + " with review notes",
      ],
      [
        "Measured wells",
        fmt(D.wells.filter((w) => ok(w.raw)).length),
        fmt(D.wells.length) + " physical wells",
      ],
      [
        "Sample IDs",
        unique(D.curves.filter((c) => c.role === "sample").map((c) => c.compound)).length,
        "Distinct names in metadata",
      ],
      [
        "High DMSO CV",
        plates.filter((p) => p.dmso_cv_pct > run.policy.cv_limit).length,
        "Above " + run.policy.cv_limit + "%",
      ],
      [
        "Low viability",
        D.paired.length ? fmt(lowCount) : "—",
        D.paired.length
          ? "Matched rows below " + run.policy.viability_floor + "%"
          : "No linked plates",
      ],
    ]) +
    `<div class="grid">
  <article class="panel">${description("Response by concentration", "Each cell shows mean signal as % DMSO. Choose a compound to inspect its curve. A low signal can reflect reduced viability.")}
  ${
    condition
      ? `<div class="toolbar"><div><label for="condition">Group / assay</label><select id="condition">${options(
          conditions.map((d) => d.group + " / " + d.assay),
          overviewIndex,
        )}</select></div>
  <div><label for="compoundFind">Compound</label><input type="search" id="compoundFind" placeholder="Filter names"></div>
  <div><label for="order">Order by</label><select id="order"><option>Compound ID</option><option>Lowest signal</option><option>Highest minimum</option></select></div></div>
  <div class="legend"><span>0%</span><div class="ramp" style="background:linear-gradient(90deg,${colour.join(",")})"></div><span>150%+</span>${key("#f2f5f6", "Missing")}${key("#bc4932", "Low paired viability")}</div>
  <div id="heat"></div>
  <div class="row separate"><small id="heatCount"></small><button id="heatExport">Export visible series ↓</button></div>`
      : "<p>No sample or control series in this study.</p>"
  }
  </article>
  <aside><article class="panel">${description("Acquisition maps", "Select a plate to inspect its wells. All maps share the 0–150% DMSO scale.")}
  <div id="minis"></div><div class="row separate"><button id="miniPrev">Previous</button><small id="miniCount"></small><button id="miniNext">Next</button></div></article></aside></div>`;
  let start = 0;
  function minis() {
    $("minis").innerHTML = plates
      .slice(start, start + 8)
      .map((p, i) => {
        const cols = p.size === 384 ? 24 : 12;
        return `<button class="mini" data-mini="${start + i}"><span>${esc(p.plate_id)}</span><svg viewBox="0 0 ${cols * 10} ${(p.size / cols) * 10}" aria-hidden="true">${byPlate
          .get(p.plate_id)
          .map(
            (w, j) =>
              `<circle cx="${(j % cols) * 10 + 5}" cy="${Math.floor(j / cols) * 10 + 5}" r="4" fill="${ok(w.pct_dmso) ? ramp(w.pct_dmso / 150) : "#e3eaea"}"/>`,
          )
          .join("")}</svg><small>CV ${pct(p.dmso_cv_pct)} · ${p.flagged} flagged</small></button>`;
      })
      .join("");
    $("miniCount").textContent =
      `${start + 1}–${Math.min(start + 8, plates.length)} of ${plates.length}`;
    $("miniPrev").disabled = !start;
    $("miniNext").disabled = start + 8 >= plates.length;
    main.querySelectorAll("[data-mini]").forEach(
      (b) =>
        (b.onclick = () => {
          plateIndex = +b.dataset.mini;
          pinned = false;
          picked = "";
          metric = "pct_dmso";
          switchTab(0);
        }),
    );
  }
  $("miniPrev").onclick = () => {
    start -= 8;
    minis();
  };
  $("miniNext").onclick = () => {
    start += 8;
    minis();
  };
  minis();
  if (!condition) return;
  function heatmap() {
    const filter = $("compoundFind").value.toLowerCase(),
      order = $("order").selectedIndex;
    const visible = profiles.filter((c) => c.compound.toLowerCase().includes(filter));
    visible.sort((a, b) => {
      if (!order) return a.compound.localeCompare(b.compound, "en-GB", { numeric: true });
      if (a.minimum_pct == null || b.minimum_pct == null)
        return Number(a.minimum_pct == null) - Number(b.minimum_pct == null);
      return (a.minimum_pct - b.minimum_pct) * (order === 1 ? 1 : -1);
    });
    const rowCap = Math.max(1, Math.min(500, Math.floor(25000 / levels.length)));
    const subset = visible.slice(0, rowCap);
    $("heat").innerHTML =
      `<div class="scroll"><table><thead><tr><th>Compound</th>${levels.map((d) => `<th>${d} µM</th>`).join("")}</tr></thead><tbody>${subset
        .map((c) => {
          const index = D.curves.indexOf(c);
          return `<tr><td><button data-series="${index}">${esc(c.compound)}${c.role === "control" ? " · control" : ""}</button></td>${levels
            .map((d) => {
              const point = lookup(c, d),
                v = point?.pct_dmso;
              const tip =
                c.compound +
                " · " +
                d +
                " µM\n" +
                pct(v) +
                " · " +
                (point?.units_valid || 0) +
                " units\n" +
                nice(point?.pair_status || "No data");
              return `<td><button data-tip="${esc(tip)}" data-series="${index}" style="background:${ok(v) ? ramp(v / 150) : "#f2f5f6"};color:${ok(v) && v < 64 ? "#fff" : "#102c33"}" class="${point?.pair_status.includes("low_viability_signal") ? "lowPair" : ""}">${fmt(v)}</button></td>`;
            })
            .join("")}</tr>`;
        })
        .join("")}</tbody></table></div>`;
    $("heatCount").textContent = `${subset.length} of ${visible.length} matching profiles`;
    $("heatExport").disabled = !subset.length;
    $("heatExport").onclick = () =>
      tsv(
        "response_matrix",
        subset.flatMap((c) => levels.map((d) => lookup(c, d)).filter(Boolean)),
      );
    $("heat")
      .querySelectorAll("[data-series]")
      .forEach(
        (b) =>
          (b.onclick = () => {
            profileIndex = +b.dataset.series;
            switchTab(2);
          }),
      );
  }
  $("order").onchange = heatmap;
  $("compoundFind").oninput = heatmap;
  $("condition").onchange = (e) => {
    overviewIndex = +e.target.value;
    overviewView();
  };
  heatmap();
}

function methodsView() {
  const t = run.policy;
  main.innerHTML = `<article class="panel copy"><h2>Analysis record</h2>
      <p>${esc(run.generated_utc)}  /  ${esc(run.engine || "Python " + run.python)}  /  PlateLume ${esc(run.version)}</p>
      <h3>Raw measurements</h3><p>Missing and unreadable signals remain empty. A near-floor flag marks signals below ${pct(100 * t.low_fraction)} of a positive plate median. Absolute robust z scores of at least ${t.robust_limit} are flagged using 1.4826 × MAD. All numeric readings contribute to spatial summaries. An edge shift beyond ±${t.edge_limit}% prompts review.</p>
      <h3>Plate controls</h3><p>Signal is 100 × raw / arithmetic mean of valid DMSO wells on the same plate. A value of 100% equals the vehicle mean. Values below 100% represent lower signal. A positive mean and at least ${t.min_dmso} readings are required. DMSO CV above ${t.cv_limit}% and Z′ below ${t.z_limit} prompt review. Lower CV indicates more consistent vehicle readings. Higher Z′ indicates better separation relative to control spread. Z′ requires one lower-signal positive condition with at least two valid measurements. Flags do not exclude values. The role exclude suppresses a well’s normalised values.</p>
      <h3>Interpretation</h3><p>Technical wells are collapsed by median within each unit. Doses show the arithmetic mean across units. A group determines which profiles can be combined. Viability uses its own DMSO mean, with a review threshold of ${t.viability_floor}%. HiBiT is never divided by viability. Reduced luminescence alone cannot establish target degradation.</p>
      <p>Curve fitting requires at least six distinct positive concentrations and a supported descending response. PCA uses complete, centred and scaled compound profiles. All methods and limitations are documented in the software manual.</p>
      </article><article class="panel">${description("Export data", "The offline report contains the analysis tables. Tables download as TSV. The run record includes settings, file hashes and design decisions.")}
      <div class="toolbar"><button id="runRecord">run.json ↓</button>${run.tables.map((k) => `<button data-table="${esc(k)}">${esc(k)}.tsv ↓</button>`).join("")}</div>
      <div class="separate"><button id="exportMap">Export selected layout ↓</button><p class="sub">${esc(plate().plate_id)}. Edit the map in a separate copy and rerun the analysis. Only confirmed DMSO wells should use the dmso role.</p></div>
      </article><article class="panel"><h2>Source fingerprints</h2>${table(run.inputs, [
        ["file", "File"],
        ["sha256", "SHA-256", (s) => `<code>${esc(s)}</code>`],
      ])}</article>`;
  main
    .querySelectorAll("[data-table]")
    .forEach((b) => (b.onclick = () => tsv(b.dataset.table, D[b.dataset.table])));
  $("runRecord").onclick = () =>
    download("run.json", JSON.stringify(run, null, 2) + "\n", "application/json");
  $("exportMap").onclick = exportMap;
}
function choosePlate(index) {
  plateIndex = index;
  pinned = false;
  picked = "";
  switchTab(tab);
}
function switchTab(index, flags = false) {
  tab = index;
  $("tip").hidden = true;
  $("platePick").hidden = ![0, 5, 6].includes(index);
  $("plate").value = String(plateIndex);
  document
    .querySelectorAll("nav button")
    .forEach((b, i) => b.setAttribute("aria-pressed", String(tabOrder[i] === index)));
  [plateView, compareView, profileView, pcaView, wellsView, editorView, methodsView, overviewView][
    index
  ](flags);
  window.scrollTo(0, 0);
}
$("title").textContent = document.title = run.title;
$("studyKind").textContent = run.synthetic
  ? "Synthetic data  /  demonstration"
  : plates.every((p) => p.assay === "hibit")
    ? "Endpoint luminescence"
    : "Endpoint assays";
$("overview").textContent = [
  plates.length + (plates.length === 1 ? " acquisition" : " acquisitions"),
  fmt(D.wells.length) + " wells",
  unique(plates.map((p) => (p.assay === "hibit" ? "HiBiT" : "Viability"))).join(" and "),
  plates.filter((p) => p.denominator).length + " normalised",
].join("   /   ");
$("release").textContent = "Offline report    /    v" + run.version;
$("footer").textContent =
  "Generated " + run.generated_utc.replace("T", " ").replace("+00:00", " UTC");
$("plate").innerHTML = options(
  plates.map((p) => p.plate_id),
  plateIndex,
);
$("plate").onchange = (e) => choosePlate(+e.target.value);
$("export").onclick = () => tsv("wells", D.wells);
const caveats = [];
const assumed = plates.filter((p) => p.repeat_type === "assumed_biological");
if (assumed.length)
  caveats.push(
    "n1 and n2 are assumed to be independent biological replicates for " +
      assumed.length +
      " acquisitions. Confirm before interpreting between-unit variation.",
  );
const unknown = plates.filter((p) => p.randomised === "unknown").length;
if (unknown)
  caveats.push(
    "Randomisation is unconfirmed for " +
      unknown +
      " of " +
      plates.length +
      " acquisitions. These are assumed non-randomised.",
  );
if (plates.some((p) => p.randomised !== "yes"))
  caveats.push("Dose and well position may coincide. Check the layout for spatial effects.");
if (caveats.length)
  $("designNote").innerHTML = note("Design assumptions and cautions", caveats.join(" "), true);
$("tabs").innerHTML = tabOrder.map((i) => `<button>${esc(tabs[i])}</button>`).join("");
[...$("tabs").children].forEach((b, i) => (b.onclick = () => switchTab(tabOrder[i])));
document.addEventListener("pointermove", (e) => {
  const tip = $("tip"),
    value = e.target.dataset?.tip;
  if (!value) {
    tip.hidden = true;
    return;
  }
  tip.textContent = value;
  tip.hidden = false;
  tip.style.left = Math.max(4, Math.min(innerWidth - tip.offsetWidth - 10, e.clientX + 14)) + "px";
  tip.style.top =
    (e.clientY + tip.offsetHeight + 20 > innerHeight
      ? e.clientY - tip.offsetHeight - 8
      : e.clientY + 14) + "px";
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    $("tip").hidden = true;
    pinned = false;
  }
});
switchTab(0);
