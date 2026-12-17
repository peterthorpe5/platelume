"use strict";
function rawNumber(token) {
  const t = clean(token),
    x = Number(t);
  if (/^(|NA|N\/A|NAN|-|ND|#N\/A)$/i.test(t)) return [null, "missing"];
  if (t.startsWith("=")) return [null, "formula"];
  if (/^(OVER|SAT|OVR|>)/i.test(t)) return [null, "overflow"];
  if (
    !numbers.test(t) ||
    !Number.isFinite(x) ||
    Math.abs(x) > 1e40 ||
    (x !== 0 && Math.abs(x) < 1e-30)
  )
    return [null, "invalid"];
  return [x, x <= 0 ? "nonpositive" : ""];
}
function validKey(value, label) {
  assertInput(value && !/^[=+@-]|[\x00-\x1f\x7f]/.test(value), "Enter a valid " + label + ".");
  return value;
}
function makeLayout({ book, sheet, size, label }) {
  const data = tableRows(book, sheet, ["well", "role"], CONFIG.mapFields);
  const map = new Map();
  for (const row of data) {
    const well = canonicalWell(row.well, size),
      role = row.role.toLowerCase(),
      compound = row.compound || "";
    const where = label + " · " + well + " ";
    assertInput(
      !map.has(well) && CONFIG.roles.includes(role),
      where + "has a repeated well or invalid role.",
    );
    const dose_um = row.dose_um ? numberField(row.dose_um, where + "dose_um") : null;
    assertInput(
      dose_um === null || (dose_um >= 0 && dose_um <= 1e12),
      where + "needs a finite dose_um in µM within range.",
    );
    if (compound) validKey(compound, "compound ID at " + where);
    const name = compound.toLowerCase();
    if (CONFIG.treated.includes(role)) {
      assertInput(
        name && !CONFIG.placeholders.includes(name),
        where + "needs a compound ID in the metadata.",
      );
      assertInput(dose_um > 0, where + "needs a positive dose_um in µM.");
    }
    assertInput(
      !(role === "dmso" && name && name !== "dmso") &&
        !(name === "dmso" && !["dmso", "exclude"].includes(role)),
      where + "has conflicting DMSO and compound labels.",
    );
    assertInput(
      !(["dmso", "blank", "unassigned"].includes(role) && dose_um),
      where + "cannot have a non-zero concentration.",
    );
    assertInput(role !== "unassigned" || !compound, where + "needs a role for " + compound);
    map.set(well, {
      well,
      role,
      compound,
      dose_um,
      source_plate: row.source_plate || "",
      source_well: row.source_well || "",
      well_note: row.well_note || "",
    });
  }
  return wellNames(size).map((w) => map.get(w) || { well: w, role: "unassigned" });
}
function checkControls(plate, policy) {
  const controls = [],
    missing = [];
  plate.layout.forEach((w, i) => {
    if (w.role === "dmso") {
      const [v] = rawNumber(plate.values[i][0]);
      if (v !== null) controls.push(v);
    } else if (w.role === "unassigned") missing.push(w.well);
  });
  assertInput(
    controls.length >= policy.min_dmso && sum(controls) > 0,
    plate.plate_id +
      " needs explicit role=dmso wells with at least " +
      policy.min_dmso +
      " numeric readings and a positive mean. Found " +
      controls.length +
      " usable DMSO readings. " +
      missing.length +
      " unassigned wells. Check the map.",
  );
  assertInput(
    !missing.length,
    plate.plate_id +
      " has " +
      missing.length +
      " unassigned wells including " +
      missing.slice(0, 5).join(", ") +
      ". Complete every role, including blank or exclude where appropriate.",
  );
}
function assignRepeats(plates) {
  const candidates = new Map(),
    occupied = new Set(plates.map((p) => p.group));
  for (const p of plates) {
    if (!["", "unknown"].includes(p.repeat_type) || p.group !== p.plate_id || p.unit !== p.plate_id)
      continue;
    for (const id of [p.plate_id, p.identity]) {
      const pattern = /(?<![a-zA-Z0-9])n([12])(?![a-zA-Z0-9])/gi,
        found = Array.from(id.matchAll(pattern));
      if (!found.length) continue;
      if (found.length === 1) {
        const title = "Assumed / " + id.replace(pattern, "n1+n2");
        const key = JSON.stringify([title, p.assay, p.cell_line, p.time_h, p.batch]);
        if (!candidates.has(key)) candidates.set(key, []);
        candidates.get(key).push({ p, title, n: found[0][1] });
      }
      break;
    }
  }
  for (const items of candidates.values()) {
    if (items.length !== 2 || items[0].n === items[1].n || occupied.has(items[0].title)) continue;
    for (const { p, title } of items) {
      p.group = title;
      p.repeat_type = "assumed_biological";
      occupied.add(title);
    }
  }
}
function designRow(spec, read) {
  const plate_id = validKey(spec.plate_id || read.identity, "plate_id"),
    assay = (spec.assay || "hibit").toLowerCase();
  const time_h = spec.time_h ? numberField(spec.time_h, plate_id + " time_h") : null;
  const repeat_type = (spec.repeat_type || "").toLowerCase(),
    randomised = (spec.randomised || "unknown").toLowerCase();
  assertInput(
    ["yes", "no", "unknown"].includes(randomised),
    "Use yes, no or unknown for randomised on " + plate_id,
  );
  assertInput(["hibit", "viability"].includes(assay), "assay must be hibit or viability.");
  assertInput(time_h === null || time_h >= 0, "Invalid exposure for " + plate_id);
  assertInput(
    ["", "unknown", "biological", "technical", "single", "reread", "assumed_biological"].includes(
      repeat_type,
    ),
    "Unknown repeat_type for " + plate_id,
  );
  if (!["", "single", "unknown"].includes(repeat_type))
    assertInput(spec.group && spec.unit, "Supply group and unit for " + plate_id);
  if (repeat_type === "unknown")
    assertInput(
      !spec.group && !spec.unit,
      "Leave group and unit empty when repeat_type is unknown.",
    );
  return {
    ...read,
    plate_id,
    assay,
    group: validKey(spec.group || plate_id, "group"),
    unit: validKey(spec.unit || plate_id, "unit"),
    pair: spec.pair ? validKey(spec.pair, "pair") : "",
    time_h,
    repeat_type,
    randomised,
    cell_line: spec.cell_line || "",
    batch: spec.batch || "",
    plate_note: spec.plate_note || "",
  };
}
const baseName = (text) => text.split(/[\\/]/).at(-1);
async function prepareStudy({ metadata, raw, reference, policy }) {
  assertInput(
    metadata.length && raw.length,
    "Select a complete metadata file and the raw reader file(s).",
  );
  const files = new Map(),
    cache = new Map(),
    readers = new Map(),
    maps = new Map(),
    ids = new Set(),
    seen = new Set();
  for (const f of [...metadata, ...raw, ...reference]) {
    assertInput(!files.has(f.name), "Duplicate filename " + f.name + ". Use unique filenames.");
    files.set(f.name, f);
  }
  async function get(name) {
    const key = baseName(name);
    assertInput(
      files.has(key),
      "Missing file " + name + ". Select the exact filename specified in the metadata.",
    );
    if (!cache.has(key)) cache.set(key, await decodeFile(files.get(key)));
    return cache.get(key);
  }
  const manifests = [];
  for (const f of metadata) {
    const entry = await get(f.name);
    if (entry.book.has("Plates") || entry.book.get("")?.[0]?.includes("file"))
      manifests.push(entry);
  }
  assertInput(
    manifests.length === 1 || metadata.length === 1,
    "Select one Plates workbook or study TSV and its layouts, or one shared layout.",
  );
  const manifest = manifests[0];
  const specs = manifest
    ? tableRows(manifest.book, "Plates", ["file"], CONFIG.fields)
    : raw.map((f) => ({ file: f.name }));
  const usedMaps = new Set(),
    plates = [];
  for (const spec of specs) {
    const file = baseName(spec.file);
    assertInput(
      raw.some((f) => f.name === file),
      "Missing reader file " + spec.file + ". Match the file column to a selected reader filename.",
    );
    const entry = await get(file);
    if (!readers.has(file)) {
      const stem = file.replace(/\.[^.]+$/, "");
      readers.set(
        file,
        entry.book.has("") ? longReads(entry.book, stem) : excelReads(entry.book, stem),
      );
    }
    const reads = readers.get(file).filter((read) => !spec.sheet || spec.sheet === read.sheet);
    assertInput(
      reads.length && (!manifest || reads.length === 1),
      "Choose exactly one sheet for " +
        file +
        " from " +
        readers
          .get(file)
          .map((r) => r.sheet)
          .join(", "),
    );
    for (const read of reads) {
      const plate = designRow(spec, read),
        key = JSON.stringify([entry.sha256, read.sheet]);
      assertInput(
        !seen.has(key) && !ids.has(plate.plate_id),
        "Duplicate acquisition or plate_id " + plate.plate_id,
      );
      seen.add(key);
      ids.add(plate.plate_id);
      const mapFile = manifest
        ? spec.layout || (spec.map_sheet && manifest.file)
        : metadata[0].name;
      assertInput(
        mapFile,
        "Supply layout or map_sheet for " + plate.plate_id + " with explicit DMSO positions.",
      );
      assertInput(
        metadata.some((f) => f.name === baseName(mapFile)),
        "Missing layout " + mapFile + ". Add it to the metadata selection.",
      );
      const map = await get(mapFile),
        sheet = spec.map_sheet || "Layout";
      assertInput(!spec.map_sheet || !map.book.has(""), "map_sheet requires an Excel workbook.");
      usedMaps.add(map.file);
      const label = map.file + (map.book.has("") ? "" : " / " + sheet);
      const hash = JSON.stringify([map.file, sheet, read.values.length]);
      if (!maps.has(hash))
        maps.set(hash, makeLayout({ book: map.book, sheet, size: read.values.length, label }));
      plate.layout = maps.get(hash);
      plate.file = file;
      checkControls(plate, policy);
      plates.push(plate);
    }
  }
  for (const f of raw)
    assertInput(readers.has(f.name), "Reader file missing from manifest — " + f.name);
  for (const f of metadata)
    assertInput(
      f.name === manifest?.file || usedMaps.has(f.name),
      "Unreferenced layout — " + f.name,
    );
  assignRepeats(plates);
  for (const p of plates) {
    const all = plates.filter((q) => q.group === p.group);
    assertInput(
      all.every((q) => q.cell_line === p.cell_line && q.time_h === p.time_h),
      "Each group must have consistent cell_line and time_h.",
    );
    if (p.pair) {
      const pair = plates.filter((q) => q.pair === p.pair);
      assertInput(
        pair.length === 2 &&
          pair[0].assay !== pair[1].assay &&
          pair.every((q) => q.group === p.group && q.unit === p.unit),
        "Pair " + p.pair + " needs one plate of each assay with equal group and unit.",
      );
    }
  }
  let settings = {};
  if (reference.length) {
    const refs = Array.from(
      (await get(reference[0].name)).book.values(),
      (rows) => readSettings(rows).settings,
    ).filter((x) => Object.keys(x).length);
    assertInput(
      refs.length &&
        refs.every(
          (x) =>
            JSON.stringify(Object.entries(x).sort()) ===
            JSON.stringify(Object.entries(refs[0]).sort()),
        ),
      "Select one consistent reference protocol.",
    );
    settings = refs[0];
  }
  const inputs = Array.from(cache.values(), ({ file, sha256 }) => ({ file, sha256 }));
  return { plates: plates.sort((a, b) => cmp(a.plate_id, b.plate_id)), inputs, settings };
}
