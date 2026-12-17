"use strict";
// Offline XLSX and TSV decoding. Only named XML parts are read, with bounded expansion.
const fileSuffix = (file) => file.name.split(".").at(-1).toLowerCase();
const clean = (value) => String(value ?? "").trim();
const distinct = (list) => [...new Set(list)];
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
const series = (n) => Array.from({ length: n }, (_, i) => i);
const alpha = (n) => String.fromCharCode(65 + n);
const xlColumn = (n) => (n >= 26 ? xlColumn(Math.floor(n / 26) - 1) : "") + alpha(n % 26);
const assertInput = (condition, message) => {
  if (!condition) throw new Error(message);
};
const utf8 = (bytes) => new TextDecoder("utf-8", { fatal: true }).decode(bytes);
const descendants = (el, tag) => Array.from(el.getElementsByTagNameNS("*", tag));
const columnNumber = (a) => Array.from(a).reduce((x, c) => x * 26 + c.charCodeAt(0) - 64, 0) - 1;
const numbers = /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;
function numberField(value, label) {
  const x = Number(value);
  assertInput(
    numbers.test(clean(value)) && Number.isFinite(x),
    label + " must be a finite number.",
  );
  return x;
}
const crcLookup = series(256).map((i) => {
  for (let k = 0; k < 8; k++) i = (i >>> 1) ^ (i & 1 ? 0xedb88320 : 0);
  return i;
});
function crc32(bytes) {
  let c = 0xffffffff;
  for (const value of bytes) c = (c >>> 8) ^ crcLookup[(c ^ value) & 255];
  return (c ^ 0xffffffff) >>> 0;
}
async function unpack(bytes, method, length) {
  if (method === 0) return bytes;
  assertInput(
    method === 8 && window.DecompressionStream,
    "Use a current browser supporting DEFLATE, or use TSV files.",
  );
  const stream = new Blob([bytes])
    .stream()
    .pipeThrough(new DecompressionStream("deflate-raw"))
    .getReader();
  const data = new Uint8Array(length);
  let offset = 0;
  for (;;) {
    const { value, done } = await stream.read();
    if (done) break;
    if (offset + value.length > length) {
      await stream.cancel();
      throw Error("Invalid compressed length in workbook.");
    }
    data.set(value, offset);
    offset += value.length;
  }
  assertInput(offset === length, "Truncated workbook part.");
  return data;
}
function workbookParts(buffer) {
  const view = new DataView(buffer);
  const u16 = (i) => view.getUint16(i, true),
    u32 = (i) => view.getUint32(i, true);
  let end = buffer.byteLength - 22;
  while (end >= Math.max(0, buffer.byteLength - 65557) && u32(end) !== 0x06054b50) end--;
  assertInput(
    end >= 0 && u32(end) === 0x06054b50 && u16(end + 10) <= 4096,
    "Unreadable or encrypted XLSX. Save an ordinary .xlsx workbook.",
  );
  const parts = new Map();
  let offset = u32(end + 16),
    total = 0;
  for (let i = 0; i < u16(end + 10); i++) {
    assertInput(
      u32(offset) === 0x02014b50 && !(u16(offset + 8) & 1),
      "Malformed or encrypted XLSX.",
    );
    const len = u16(offset + 28),
      name = utf8(new Uint8Array(buffer, offset + 46, len)),
      size = u32(offset + 24);
    total += size;
    assertInput(
      !parts.has(name) && total <= 134217728 && size <= 33554432,
      "Repeated or oversized workbook part. Split this workbook.",
    );
    parts.set(name, {
      pos: u32(offset + 42),
      method: u16(offset + 10),
      length: u32(offset + 20),
      size,
      crc: u32(offset + 16),
    });
    offset += 46 + len + u16(offset + 30) + u16(offset + 32);
  }
  return async function xml(name, optional = false) {
    if (optional && !parts.has(name)) return null;
    const part = parts.get(name);
    assertInput(part && u32(part.pos) === 0x04034b50, "Missing or invalid Excel part " + name);
    const { pos, method, length, size, crc } = part;
    const start = pos + 30 + u16(pos + 26) + u16(pos + 28);
    const data = await unpack(new Uint8Array(buffer, start, length), method, size);
    assertInput(
      data.length === size && crc32(data) === crc,
      "Excel integrity check failed for " + name,
    );
    const source = utf8(data);
    assertInput(!/<!DOCTYPE|<!ENTITY/i.test(source), "Unsupported XML declaration.");
    const doc = new DOMParser().parseFromString(source, "application/xml");
    assertInput(!descendants(doc, "parsererror").length, "Invalid Excel XML in " + name);
    return doc;
  };
}
async function excelBook(buffer) {
  const xml = workbookParts(buffer),
    book = await xml("xl/workbook.xml");
  const links = await xml("xl/_rels/workbook.xml.rels");
  const targets = new Map(
    descendants(links, "Relationship")
      .filter((e) => !e.hasAttribute("TargetMode") || e.getAttribute("TargetMode") === "Internal")
      .map((e) => [e.getAttribute("Id"), e.getAttribute("Target")]),
  );
  const strings = await xml("xl/sharedStrings.xml", true);
  const richText = (e) =>
    descendants(e, "t")
      .map((t) => t.textContent)
      .join("");
  const shared = strings ? descendants(strings, "si").map(richText) : [];
  const sheets = new Map();
  for (const node of descendants(book, "sheet")) {
    const title = node.getAttribute("name"),
      id = [...node.attributes].find((a) => a.localName === "id")?.value;
    const part = targets.get(id);
    assertInput(part && !sheets.has(title), "Missing or duplicate worksheet " + title);
    const path = part.startsWith("/") ? part.slice(1) : "xl/" + part.replace(/^\.\//, "");
    if (!path.startsWith("xl/worksheets/")) continue;
    const doc = await xml(path),
      rows = [];
    for (const cell of descendants(doc, "c")) {
      const ref = cell.getAttribute("r"),
        match = /^([A-Z]{1,3})([1-9]\d*)$/.exec(ref);
      assertInput(match, "Missing Excel cell reference in " + title);
      const r = Number(match[2]) - 1,
        c = columnNumber(match[1]);
      assertInput(
        r < 5000 && c < 256,
        title + " exceeds the worksheet limit of 5,000 rows and 256 columns.",
      );
      const type = cell.getAttribute("t"),
        v = descendants(cell, "v")[0]?.textContent ?? "";
      let val = v;
      if (descendants(cell, "f").length)
        val = "=" + (descendants(cell, "f")[0].textContent || "formula");
      else if (type === "s") {
        assertInput(
          /^\d+$/.test(v) && Number(v) < shared.length,
          "Invalid shared string in " + title,
        );
        val = shared[Number(v)];
      } else if (type === "inlineStr") val = richText(cell);
      else if (type === "b") val = v === "1" ? "True" : "False";
      else if ((type === null || type === "n") && v !== "" && numbers.test(v)) val = Number(v);
      rows[r] ??= [];
      assertInput(!(c in rows[r]), "Repeated cell " + ref + " in " + title);
      rows[r][c] = val;
    }
    sheets.set(
      title,
      Array.from(rows, (row) => Array.from(row || [], clean)),
    );
  }
  return sheets;
}
function parseTSV(text) {
  const rows = [];
  let row = [],
    token = "",
    quoted = false,
    closed = false;
  text = text.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
  for (let i = 0; i <= text.length; i++) {
    const c = text[i] ?? "\n";
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          token += '"';
          i++;
        } else {
          quoted = false;
          closed = true;
        }
      } else token += c;
    } else if (c === "\t" || c === "\n") {
      row.push(token.trim());
      token = "";
      closed = false;
      if (c === "\n") {
        if (row.length > 1 || row[0]) rows.push(row);
        row = [];
      }
    } else if (c === '"' && !token && !closed) quoted = true;
    else {
      assertInput(!closed, "Invalid quoting in TSV.");
      token += c;
    }
  }
  assertInput(!quoted, "Unclosed quote in TSV.");
  return rows;
}
function tableRows(book, sheet, required, allowed) {
  const rows = book.get("") || book.get(sheet);
  assertInput(rows, "Missing metadata sheet " + sheet);
  const at = rows
    .slice(0, book.has("") ? 1 : 25)
    .findIndex((r) => required.every((k) => r.includes(k)));
  assertInput(at >= 0, sheet + " needs the column headers " + required.join(", "));
  const headers = rows[at],
    fields = headers.filter(Boolean);
  assertInput(
    distinct(fields).length === fields.length &&
      fields.every((x) => allowed.includes(x)) &&
      (!book.has("") || fields.length === headers.length),
    sheet + " has invalid or repeated columns. Supported fields include " + allowed.join(", "),
  );
  const records = [];
  for (let i = at + 1; i < rows.length; i++) {
    const cells = rows[i];
    if (!book.has("") && !cells.some(Boolean)) continue;
    assertInput(
      !book.has("") || cells.length === headers.length,
      sheet + " has a ragged row " + (i + 1),
    );
    const row = {};
    for (let j = 0; j < Math.max(headers.length, cells.length); j++) {
      const key = headers[j],
        v = cells[j] || "";
      assertInput(
        !v || (key && !/[\x00-\x1f\x7f]/.test(v) && (book.has("") || !v.startsWith("="))),
        sheet + " has an invalid cell or formula on row " + (i + 1),
      );
      if (key) row[key] = v;
    }
    records.push(row);
  }
  assertInput(records.length, "Empty table " + sheet);
  return records;
}
function wellNames(size) {
  assertInput([96, 384].includes(size), "Plate size must be 96 or 384.");
  const cols = size === 96 ? 12 : 24;
  return series(size).map((i) => alpha(Math.floor(i / cols)) + (1 + (i % cols)));
}
function canonicalWell(text, size) {
  const match = /^([A-P])0?([1-9]|1\d|2[0-4])$/.exec(text.toUpperCase());
  assertInput(
    match && (size === 384 || (match[1] <= "H" && Number(match[2]) <= 12)),
    "Invalid well " + text + " for " + size + " wells.",
  );
  return match[1] + Number(match[2]);
}
function longReads(book, stem) {
  const blocks = new Map();
  for (const [i, row] of tableRows(
    book,
    "Reader",
    ["well", "raw"],
    ["well", "raw", "plate_id", "size"],
  ).entries()) {
    const name = row.plate_id || stem;
    if (!blocks.has(name)) blocks.set(name, []);
    blocks.get(name).push({ ...row, line: i + 2 });
  }
  return Array.from(blocks, ([identity, rows]) => {
    const size = Number(rows[0].size || rows.length);
    const names = wellNames(size),
      cells = new Map();
    for (const row of rows) {
      assertInput(
        Number(row.size || rows.length) === size,
        "Inconsistent plate size for " + identity,
      );
      const well = canonicalWell(row.well, size);
      assertInput(!cells.has(well), "Duplicate reader address " + well);
      cells.set(well, [row.raw, "line " + row.line]);
    }
    return {
      identity,
      sheet: identity,
      meta: {},
      protocol: {},
      values: names.map((w) => cells.get(w) || ["", ""]),
    };
  });
}
function readSettings(rows) {
  const meta = {},
    settings = {};
  for (const row of rows) {
    const first = row[0] || "",
      i = first.indexOf(":");
    if (i < 0) continue;
    const label = first.slice(0, i).trim().toLowerCase(),
      value = first.slice(i + 1).trim() || row[1] || "";
    if (["test id", "test name", "id1", "date", "time"].includes(label)) meta[label] = value;
    if (CONFIG.settings.includes(label)) settings[label] = value;
  }
  return { meta, settings };
}
function excelReads(book, stem) {
  const sheets = Array.from(book, ([sheet, rows]) => ({
    sheet,
    rows,
    ...readSettings(rows),
    markers: rows.flatMap((r, i) => (r.some((x) => /^raw data/i.test(x)) ? [i] : [])),
  }));
  const labelled = sheets.some((x) => x.markers.length),
    protocols = new Map(),
    reads = [];
  for (const { meta, settings } of sheets) {
    const id = meta["test id"];
    if (id && Object.keys(settings).length) {
      assertInput(
        !protocols.has(id) ||
          JSON.stringify(Object.entries(protocols.get(id)).sort()) ===
            JSON.stringify(Object.entries(settings).sort()),
        "Conflicting protocols for Test ID " + id,
      );
      protocols.set(id, settings);
    }
  }
  for (const { sheet, rows, markers, meta, settings } of sheets) {
    if (/protocol information/i.test(sheet)) continue;
    const endpoint = /end point/i.test(sheet);
    if (labelled && !markers.length) {
      assertInput(!endpoint, "Missing raw data label in " + sheet);
      continue;
    }
    const grids = [];
    for (let i = 0; i < rows.length - 1; i++) {
      const row = rows[i];
      for (let j = 1; j < row.length - 1; j++) {
        if (row[j] !== "1" || row[j + 1] !== "2" || rows[i + 1][j - 1]?.toUpperCase() !== "A")
          continue;
        if (markers.length && !markers.some((m) => i > m && i <= m + 3)) continue;
        const labels = row.slice(j);
        while (labels.length && !labels.at(-1)) labels.pop();
        const width = labels.length,
          height = width === 12 ? 8 : 16;
        assertInput(
          [12, 24].includes(width) && labels.every((v, k) => v === String(k + 1)),
          sheet + " has invalid column labels.",
        );
        assertInput(
          series(height).every((r) => rows[i + 1 + r]?.[j - 1]?.toUpperCase() === alpha(r)),
          sheet + " has missing or out-of-order rows.",
        );
        grids.push(
          series(height).flatMap((r) =>
            series(width).map((c) => [rows[i + 1 + r][j + c] ?? "", xlColumn(j + c) + (i + r + 2)]),
          ),
        );
      }
    }
    assertInput(
      grids.length === 1 || (!grids.length && !endpoint && !markers.length),
      "Expected one unambiguous endpoint grid in " + sheet,
    );
    if (grids.length) {
      const protocol = protocols.get(meta["test id"]) || settings;
      const size = /\b(96|384)\b/.exec(protocol["microplate name"] || "");
      assertInput(
        !size || Number(size[1]) === grids[0].length,
        "Protocol size differs in " + sheet,
      );
      reads.push({
        sheet,
        identity: meta.id1 || stem + "_" + (meta["test id"] || sheet),
        values: grids[0],
        protocol,
        meta,
      });
    }
  }
  assertInput(
    reads.length,
    "No endpoint grid in " + stem + ". Check that this is the reader export.",
  );
  return reads;
}
async function decodeFile(file) {
  try {
    assertInput(
      ["xlsx", "tsv"].includes(fileSuffix(file)) && file.size <= 67108864,
      "Choose .xlsx or .tsv up to 64 MiB.",
    );
    const buf = await file.arrayBuffer();
    const book =
      fileSuffix(file) === "xlsx" ? await excelBook(buf) : new Map([["", parseTSV(utf8(buf))]]);
    const digest = await crypto.subtle.digest("SHA-256", buf);
    const sha256 = Array.from(new Uint8Array(digest), (n) => n.toString(16).padStart(2, "0")).join(
      "",
    );
    return { book, file: file.name, sha256 };
  } catch (error) {
    throw Error(file.name + " — " + error.message);
  }
}
