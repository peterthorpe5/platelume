"use strict";
const el = (id) => document.getElementById(id),
  CONFIG = JSON.parse(el("config").textContent);
const decode64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const inputSet = { metadata: [], raw: [] };
const examples = Object.entries(CONFIG.workbooks).map(
  ([name, content]) => new File([decode64(content)], name),
);
const demoFiles = Object.entries(CONFIG.demo).map(([name, content]) => new File([content], name));
const demoSource = {
  metadata: demoFiles.filter((f) => f.name === "study.tsv" || f.name.endsWith("_layout.tsv")),
  raw: demoFiles.filter((f) => f.name !== "study.tsv" && !f.name.endsWith("_layout.tsv")),
  reference: [],
};
const thresholdNames = {
  min_dmso: "Minimum DMSO count",
  cv_limit: "DMSO CV limit (%)",
  edge_limit: "Edge shift limit (%)",
  z_limit: "Z′ threshold",
  robust_limit: "Absolute robust z",
  low_fraction: "Near-floor fraction",
  viability_floor: "Viability signal floor (%)",
};
let activeReport = "",
  busy = false;
function drawPlate() {
  const palette = ["#6c87ce", "#67a3d6", "#4ab9bf", "#66d1b0", "#a2e1bd", "#f0df90", "#f5b874"];
  let svg =
    '<g transform="translate(30 33) rotate(-9 230 120) skewX(8)"><rect x="-15" y="-16" width="454" height="270" rx="19" fill="#baf9ec" fill-opacity=".055" stroke="#88dcd2" stroke-opacity=".5"/>';
  for (let j = 0; j < 16; j++)
    for (let i = 0; i < 24; i++) {
      const value =
        0.49 +
        0.24 * Math.cos(0.31 * i + 0.23 * j) +
        0.15 * Math.sin(0.85 * j - 0.43 * i) +
        0.13 * Math.cos(3.7 * i + 0.7 * j);
      const colour = palette[Math.min(6, Math.max(0, Math.floor(7 * value)))];
      svg +=
        '<circle cx="' +
        (6 + i * 17.8) +
        '" cy="' +
        (6 + j * 15) +
        '" r="5.4" fill="' +
        colour +
        '" opacity="' +
        (0.35 + (0.6 * i) / 23) +
        '"/>';
    }
  el("art").innerHTML = svg + "</g>";
}
function saveFile(blob, name) {
  const url = URL.createObjectURL(blob),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
function blankLayout(size) {
  const lines = [
    "well\trole\tcompound\tdose_um\tsource_plate\tsource_well\twell_note",
    ...wellNames(size).map((w) => w + "\tunassigned\t\t\t\t\t"),
  ];
  saveFile(
    new Blob([lines.join("\n") + "\n"], { type: "text/tab-separated-values" }),
    "layout_" + size + ".tsv",
  );
}
function showError(error) {
  el("problem").hidden = false;
  el("reason").textContent = error.message;
  el("problem").scrollIntoView({ block: "center" });
}
function renderFiles() {
  el("problem").hidden = true;
  for (const [key, id] of [
    ["metadata", "metaList"],
    ["raw", "rawList"],
  ]) {
    const list = el(id);
    list.replaceChildren();
    inputSet[key].forEach((file, i) => {
      const row = document.createElement("div"),
        name = document.createElement("span"),
        button = document.createElement("button");
      name.textContent = file.name + " · " + Math.ceil(file.size / 1024) + " kB";
      button.textContent = "×";
      button.setAttribute("aria-label", "Remove " + file.name);
      button.onclick = () => {
        inputSet[key].splice(i, 1);
        renderFiles();
      };
      row.append(name, button);
      list.append(row);
    });
  }
  const ready = inputSet.metadata.length && inputSet.raw.length;
  el("status").textContent = ready
    ? "Ready to check " + (inputSet.raw.length + inputSet.metadata.length) + " files"
    : "Select both file types to begin";
  el("run").disabled = !ready || busy;
}
function bindFiles(key, zone, pick) {
  const drop = el(zone),
    input = el(key);
  const add = (list) => {
    try {
      const merged = [...inputSet[key]];
      for (const file of list) {
        assertInput(
          ["xlsx", "tsv"].includes(fileSuffix(file)),
          "Choose .xlsx or .tsv files. For folder access, select Use folder paths.",
        );
        assertInput(
          !merged.some((f) => f.name === file.name),
          "Remove the existing copy before adding " + file.name + " again.",
        );
        merged.push(file);
      }
      inputSet[key] = merged;
      renderFiles();
    } catch (error) {
      showError(error);
    }
  };
  el(pick).onclick = () => input.click();
  input.onchange = () => {
    add(input.files);
    input.value = "";
  };
  drop.ondragover = (e) => {
    e.preventDefault();
    drop.classList.add("drag");
  };
  drop.ondragleave = () => drop.classList.remove("drag");
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.classList.remove("drag");
    add(e.dataTransfer.files);
  };
}
function matchPaths(paths, files) {
  const list = paths
    .split(/\r?\n/)
    .map((t) => t.trim())
    .filter(Boolean);
  assertInput(list.length, "Enter at least one path in each box.");
  return list.map((raw) => {
    const path = raw.replaceAll("\\", "/").replace(/^\.\//, "");
    assertInput(!path.split("/").includes(".."), "Paths must stay inside the selected folder.");
    const hits = Array.from(files).filter((f) => {
      const rel = f.webkitRelativePath;
      return path === rel || path === rel.slice(rel.indexOf("/") + 1) || path.endsWith("/" + rel);
    });
    assertInput(hits.length === 1, "Cannot match " + raw + " inside the selected folder.");
    return hits[0];
  });
}
function loadPaths() {
  try {
    const folder = el("folder").files;
    assertInput(folder.length, "Choose a local folder to grant access first.");
    const metadata = matchPaths(el("metaPaths").value, folder),
      raw = matchPaths(el("rawPaths").value, folder);
    Object.assign(inputSet, { metadata, raw });
    renderFiles();
    el("pathBox").hidden = true;
  } catch (error) {
    showError(error);
  }
}
function populateLimits() {
  el("limits").replaceChildren();
  for (const [key, value] of Object.entries(CONFIG.policy)) {
    const label = document.createElement("label"),
      input = document.createElement("input");
    label.textContent = thresholdNames[key];
    input.type = "number";
    input.id = key;
    input.step = key === "min_dmso" ? "1" : "any";
    input.value = value;
    label.append(input);
    el("limits").append(label);
  }
}
function getPolicy() {
  const p = Object.fromEntries(
    Object.keys(CONFIG.policy).map((k) => [k, numberField(el(k).value, thresholdNames[k])]),
  );
  assertInput(
    Number.isInteger(p.min_dmso) &&
      p.min_dmso >= 2 &&
      p.low_fraction > 0 &&
      p.low_fraction < 1 &&
      p.z_limit <= 1 &&
      Math.min(p.cv_limit, p.edge_limit, p.viability_floor, p.robust_limit) > 0,
    "Check QC limits. Use at least two DMSO wells, a fraction between 0 and 1, Z′ ≤ 1 and positive limits.",
  );
  return p;
}
function renderResult(data) {
  const payload = JSON.stringify(data, (_key, value) => {
    assertInput(
      typeof value !== "number" || finite(value),
      "Non-finite analysis result. Check concentrations and signal range.",
    );
    return value;
  })
    .replaceAll("<", "\\u003c")
    .replaceAll(">", "\\u003e");
  const template = utf8(decode64(CONFIG.report));
  activeReport = template.replace("@@PAYLOAD@@", () => payload);
  el("report").srcdoc = activeReport;
  el("start").hidden = true;
  el("result").hidden = false;
  el("done").textContent =
    data.plate_qc.length +
    " acquisitions · " +
    data.wells.length.toLocaleString("en-GB") +
    " wells";
  window.scrollTo(0, 0);
}
async function runStudy(demo = false) {
  if (busy) return;
  busy = true;
  const start = el("start");
  start.inert = true;
  el("problem").hidden = true;
  el("status").textContent = "Checking files and metadata…";
  el("run").disabled = true;
  el("demo").textContent = demo ? "Opening demo…" : "Try the paired demo →";
  let failure;
  try {
    await new Promise((resolve) => setTimeout(resolve, 20));
    const selected = demo
      ? demoSource
      : { ...inputSet, reference: Array.from(el("protocol").files) };
    const policy = demo ? CONFIG.policy : getPolicy();
    const { plates, settings, inputs } = await prepareStudy({ ...selected, policy });
    el("status").textContent = "Calculating profiles and QC…";
    await new Promise((resolve) => setTimeout(resolve, 20));
    const tables = analyseStudy({ plates, settings, policy });
    const synthetic = demo || inputs.some((x) => CONFIG.examples.includes(x.sha256));
    const run = {
      title: demo
        ? "Synthetic dose series"
        : el("reportTitle").value.trim() ||
          (synthetic ? "Synthetic plate review" : "Endpoint plate review"),
      version: CONFIG.version,
      synthetic,
      policy,
      design: plates.map((p) =>
        pick(p, ["plate_id", "repeat_type", "group", "unit", "randomised"]),
      ),
      generated_utc: new Date().toISOString(),
      engine: "Offline browser",
      inputs,
      reference: selected.reference[0]?.name || "",
      tables: Object.keys(tables).filter((k) => tables[k].length),
    };
    renderResult({ ...tables, run });
  } catch (error) {
    failure = error;
  } finally {
    start.inert = false;
    busy = false;
    el("demo").textContent = "Try the paired demo →";
    renderFiles();
    if (failure) showError(failure);
  }
}
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => e.preventDefault());
bindFiles("metadata", "metazone", "pickMeta");
bindFiles("raw", "rawzone", "pickRaw");
el("guide").onclick = el("fix").onclick = () => {
  el("help").open = true;
  el("help").scrollIntoView({ block: "start" });
};
el("clear").onclick = () => {
  inputSet.metadata = [];
  inputSet.raw = [];
  for (const key of ["protocol", "folder", "metaPaths", "rawPaths", "reportTitle"])
    el(key).value = "";
  renderFiles();
};
el("folderButton").onclick = () => (el("pathBox").hidden = !el("pathBox").hidden);
el("resolve").onclick = loadPaths;
el("map96").onclick = () => blankLayout(96);
el("map384").onclick = () => blankLayout(384);
el("exampleMeta").onclick = () => saveFile(examples[0], examples[0].name);
el("exampleRaw").onclick = () => saveFile(examples[1], examples[1].name);
el("sample").onclick = () => {
  el("clear").click();
  inputSet.metadata = [examples[0]];
  inputSet.raw = [examples[1]];
  renderFiles();
  el("zones").scrollIntoView({ block: "center" });
};
el("demo").onclick = () => runStudy(true);
el("run").onclick = () => runStudy(false);
el("back").onclick = () => {
  el("result").hidden = true;
  el("start").hidden = false;
  el("report").removeAttribute("srcdoc");
  activeReport = "";
  el("run").focus();
};
el("save").onclick = () =>
  saveFile(new Blob([activeReport], { type: "text/html;charset=utf-8" }), "PlateLume_results.html");
el("resetLimits").onclick = populateLimits;
populateLimits();
renderFiles();
drawPlate();
