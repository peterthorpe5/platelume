# Metadata for a PlateLume study

Give the analyst the unedited reader export and **one map for every distinct physical layout**. Reuse the same map only if every assignment is identical. The analyst must be able to identify the contents of any destination well from the table alone. Colours, quadrant descriptions and a photograph can help cross-check a map, but cannot replace the table.

## 1. Choose a format

| Design | Metadata | Browser selection | Python option |
|---|---|---|---|
| One layout for every acquisition, all HiBiT | XLSX with a `Layout` sheet or one layout TSV | Select the map and all corresponding reader files | `--input read1.xlsx read2.xlsx --layout layout.tsv` |
| Different maps or repeated measurements | One XLSX containing `Plates` and named map tabs | Select that workbook as metadata and the raw files separately | `--manifest metadata.xlsx` |
| Many files or automated exports | One study TSV plus separate layouts | Select the study TSV and all referenced layouts together as metadata | `--manifest study.tsv` |
| Paired HiBiT and viability | A workbook or study TSV with assay and pair fields | As above, with both assays’ reader files | `--manifest metadata.xlsx` |

The shared layout mode cannot describe pairing, biological conditions or repeat overrides. Prefer a manifest for research studies. The [completed fictional example](../examples/synthetic_metadata.xlsx) shows two named maps. The same design is illustrated by [study.tsv](../examples/study.tsv) and [layout.tsv](../examples/layout.tsv), which share a layout. The workbook's displayed counters are aids to data entry. The software recounts wells directly.

## 2. Enter the well assignments

Use **one row per physical well**, all 96 or 384 positions, including unused positions. Use exact lowercase header names. The table below illustrates individual rows in a fictional design. It is a partial illustration and will fail validation on its own.

| well | role | compound | dose_um | source_plate | source_well | well_note |
|---|---|---|---:|---|---|---|
| A1 | dmso | DMSO | 0 | | | Vehicle |
| A2 | sample | Library7_A1 | 10 | Library7 | A1 | |
| B3 | sample | Library7_A1 | 5 | Library7 | A1 | |
| C4 | sample | Library7_A1 | 2.5 | Library7 | A1 | |
| D7 | control | Reference X | 1.25 | | | Control titration |
| E8 | positive | Low reference | 2 | | | Reference for Z′ |
| F9 | blank | | | | | Cell-free blank |
| G10 | exclude | | | | | Documented dispensing failure |

- **well** is the destination address on the reader. Use A1–H12 or A1–P24. Lowercase or padded labels such as `a01` are accepted. A1 and A01 refer to the same well. A duplicate fails validation.
- **role** must be a supported assignment in the table below. The software cannot infer role from the name or value of a well.
- **compound** must identify the same material consistently across doses, repeats and assays. Names are case sensitive. A source ID such as `A1` is valid when it is the recorded ID. Where multiple source plates reuse A1 for different compounds, include the library in the ID. The software groups by `compound`, independent of `source_plate`. Do not use TBD, unknown, N/A, a dash or question marks as temporary identities.
- **dose_um** is the final concentration in micromolar. Enter a number such as `2.5`, without a unit suffix. Convert 250 nM to `0.25`. Decimal points and scientific notation are accepted. For treated wells use a finite value greater than zero and at most 10¹². Multiple concentrations must occupy different rows. Never encode concentration only in colours, headings, filenames or notes.
- **source_plate**, **source_well** and **well_note** are optional trace information. They do not generate compound IDs or override the role.

| Role | Required entry and use |
|---|---|
| `dmso` | Confirmed vehicle. Mark each position explicitly. Leave compound empty or use DMSO. Leave dose empty or enter 0. Each plate needs at least three numeric readings by default and a positive arithmetic mean. |
| `sample` | Supply a compound ID and positive concentration. Used in dose summaries and eligible for PCA. |
| `control` | Supply a control ID and positive concentration, including each point of a reference dilution series. Kept separate from samples. |
| `positive` | Supply a named low-signal reference and positive concentration. Z′ uses a single reference condition, with at least two numeric readings. Mixed reference conditions suppress Z′. |
| `blank` | Confirmed blank or unused position. Use a blank or zero dose. There is no automatic blank subtraction. |
| `exclude` | Deliberately excluded position. Record the reason in `well_note`. The raw measurement remains visible, with no normalised response. |
| `unassigned` | Draft value only. Any remaining unassigned or omitted position blocks the study. |

**Before running**, compare the actual DMSO addresses against the transfer record. A complete control column must be represented by one row for each of its physical DMSO wells. If some positions in that column contain controls or samples, give those positions their true role. If a 96-well source was transferred in four regions, confirm whether positions were contiguous or interleaved, which region received each concentration, and exactly where the controls went. Check at least one source corner at every dose. PlateLume never chooses a transfer orientation.

## 3. Describe each acquisition

Use one row in `Plates` or the study TSV for every acquisition you intend to analyse. A sheet skipped in the manifest is outside the study. Make every selection explicit in multi-read workbooks.

| Field | Entry |
|---|---|
| `file` | Required. Exact reader filename, including suffix. Python resolves relative paths from the manifest directory. Browser studies match the unique selected base filename. |
| `sheet` | Exact worksheet name, including spaces and suffixes. Required when multiple acquisitions are available. For long TSV use the raw plate ID. |
| `plate_id` | Unique analysis identifier. Defaults to the reader identity. Set explicitly if the reader reused IDs. |
| `assay` | `hibit` by default or `viability`. |
| `map_sheet` | Name of an internal map worksheet. For an external XLSX, set `layout` as well. |
| `layout` | External TSV or XLSX map path. Default XLSX tab is `Layout`. Leave `map_sheet` blank for TSV. Leave `layout` blank for an internal map. Each manifest row needs a map source. |
| `cell_line`, `time_h`, `batch` | Cell line, non-negative exposure in hours, and batch ID. Enter known values. A group must have consistent cell line and exposure. Split different conditions into separate groups. |
| `group` | Comparable condition for profiles. Use different groups for different cell lines, time points or incompatible dose panels. |
| `unit` | Independent preparation ID within the group. All wells and reads with the same treatment, group, assay and unit contribute one median. |
| `repeat_type` | `biological`, `technical`, `reread`, `single`, `unknown` or blank. See below. `assumed_biological` preserves an automatic decision on replay. |
| `pair` | For paired studies use one unique key per HiBiT and viability pair. Each pair needs exactly one acquisition of each assay with the same group and unit. Leave empty otherwise. |
| `randomised` | Optional. Add this column on the header row if it is absent. Use `yes`, `no` or `unknown`. Blank or absent means unknown. Unknown is provisionally treated as non-randomised for interpretation. |
| `plate_note` | Optional context or exception details. |

### Example repeat designs

The following extracts illustrate selected design fields. Supply the corresponding file, sheet and map fields as well.

| plate_id | assay | group | unit | repeat_type | pair |
|---|---|---|---|---|---|
| KO_01 | hibit | KO_18h | prep_01 | biological | Pair01 |
| KO_01_V | viability | KO_18h | prep_01 | biological | Pair01 |
| KO_02 | hibit | KO_18h | prep_02 | biological | Pair02 |
| KO_02_V | viability | KO_18h | prep_02 | biological | Pair02 |
| WT_read1 | hibit | WT_18h | prep_A | technical | |
| WT_read2 | hibit | WT_18h | prep_A | reread | |

Here the KO condition has two independent preparations. Both WT reads contribute to one unit. A matched assay can use a different layout. Pairing matches the role, compound ID and numeric dose across the two assays.

### When the lab has yet to confirm n1 and n2

- With `repeat_type` unknown or blank and no assigned group or unit, PlateLume recognises one matching pair of n1 and n2 tokens. It checks `plate_id` first and falls back to the reader ID if the analysis ID contains neither token. A token must be isolated by non-alphanumeric delimiters or the string boundaries. `KO_n1_D1` and `KO_n2_D1` match. `KO_n10_D1` does not.
- The rest of the label, assay, cell line, exposure and batch must agree. Ambiguous or incomplete pairs stay separate. No well positions, concentrations or compound names are inferred.
- A matched pair is provisionally combined under a group beginning `Assumed /` with two distinct units. Review the banner, QC table, report and run record. Independence remains an assumption. The number of valid units can be smaller for missing measurements.
- For confirmed biological repeats, set `biological`, a common group and distinct units. For technical repeats or repeat readings use `technical` or `reread`, a common group and the same unit. For a deliberate separation, use `single` and leave group and unit blank. For `unknown` leave both blank. Explicit pairing requires group and unit information.

## 4. Save and check

Use plain values. Empty metadata cells can be blank. Do not use Excel formulae for values in the input rows. In XLSX put one header row within the first 25 rows and keep notes above it. In TSV put the header first and save as UTF-8 with tabs. Use simple identifiers starting with a letter or digit. Preserve leading zeroes in IDs by storing them as text. Remove any unrelated columns from input tables. Use the notes fields instead.

Before interpreting results, check plate counts, the mapped DMSO coordinates, the mean and CV per plate, the group and unit labels, and the expected dose list. The software validates structural consistency. It cannot independently verify whether the physical transfer followed the submitted map.
