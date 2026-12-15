# What to send with each plate

Please return the **original reader export**, the **completed metadata workbook** and, if available, the dispensing or transfer record. If your lab already has a plate plan, send it with the row and column labels visible and a key for every abbreviation. Keep the original export unchanged. If you have a separate reader protocol, send it too.

## Questions for the person who set up the experiment

1. **Which physical wells contained DMSO?** Give every destination address, including the row limits of any control column. For example, A13–H13 and A13–P13 refer to different sets of wells. Say whether any position in the column was blank, omitted or excluded.
2. **Where did each compound and dose go?** For a 96-to-384 transfer, state whether the four groups are contiguous blocks or interleaved. Confirm the dose in each group, the orientation, and the destinations for source A1 and H12 at each dose. Record any omitted wells or non-standard transfers. For the current screen, confirm where 10, 5 and 2.5 µM went. The software never assumes that order.
3. **What is in the control region?** Give every control PROTAC ID, its concentration at every well, DMSO positions, blanks, no-cell wells and known dispensing failures. Which single condition, if any, is a validated low-signal reference for Z′? A control titration needs individual doses and identities.
4. **What do n1 and n2 mean?** Are they different independent cell preparations, technical repeats of one preparation, or two reads of the same plate? Do they have identical maps? Supply an independent unit ID where known. Include plate barcode, cell line, treatment duration in hours, batch, and any relevant differences between runs.
5. **For viability**, what is measured, what is the unit, and does a higher reading mean more viable cells? Which controls represent vehicle and low signal? Identify the matching HiBiT read and the treatment pairs. If the assay or exposure differs, explain how. Do not link unrelated observations merely because the physical well matches.
6. **For dose responses**, supply the complete numeric concentration series, the original units, treatment identity and all repeats. Convert to µM before entry. Record changes in exposure time, biology or assay protocol. Confirm whether the same DMSO reference is appropriate throughout a plate.
7. **Which values need review?** Identify missing, saturated, intentionally empty or excluded wells and give a reason for each exclusion. Please provide the instrument model if known, but the endpoint software does not require it.

### Short request to forward

> Please send the original reader files and fill in the Plates and map tabs. We need the exact DMSO wells, the identity and concentration of each sample and control, and the source-to-destination mapping. Please confirm which dose went into each quadrant, whether the transfer used contiguous or alternating wells, and whether the plates used the same layout. Please also confirm whether n1 and n2 were independent preparations, technical repeats or repeat reads. If viability was measured, please tell us what was measured and which plates and treatments correspond. Leave anything uncertain as unknown or unassigned and add a note.

## Excel entry

Use the supplied workbook. The completed fictional example in [examples/synthetic_metadata.xlsx](../examples/synthetic_metadata.xlsx) shows the format. Never copy its well assignments into an experiment. Put the metadata file beside the raw files, or use paths relative to the metadata file. The metadata workbook and the reader export are separate files.

1. In **Plates**, enter one row per reader acquisition. Verify the exact filename, including any suffix added during download. The `sheet` value must match the raw tab, including spaces. The reader ID and worksheet suffix need not be in the same order.
2. In **Map_n1**, **Map_n2** or another named map, use one row per destination well. The well is on the plate in the reader. Use the role dropdown. Put stable IDs in `compound` and numeric concentrations in `dose_um`. A source A1 can appear at three different destination wells at three concentrations.
3. For identical layouts, use the same `map_sheet` for multiple acquisitions. To add a distinct layout, copy an existing map tab, clear its assignments, rename it and set `map_sheet` on the matching row. Check the DMSO and unassigned counters against the transfer record. For a 96-well destination, remove every row outside A–H and columns 1–12, retaining exactly 96 addresses.
4. Keep the column names unchanged. Use plain values in all records. Place notes in the note columns and keep each on one line. Do not merge cells, encode roles by colour alone, leave repeated labels blank, or use spreadsheet formulae inside the records. For pasted values, paste as values. Format IDs as text when leading zeros matter.
5. Save the workbook as .xlsx. Run `platelume --manifest metadata.xlsx --output-dir runs/mapped`. Examine the Layout view and control counts before interpreting results. A map full of `unassigned` entries is valid for raw QC.

### Acquisition fields

Excel uses the `Plates` tab. TSV uses one UTF-8 file with a single header. The same column names apply. Only `file` is always mandatory. Other fields become necessary for the designs below. Excel headers must appear in the first 25 rows. The packaged workbook has them in row 8. All rows below the header are data. Entirely empty Excel rows are ignored.

| Field | Entry and meaning |
|---|---|
| `file` | The source .xlsx or .tsv, including suffix. Relative paths start at the manifest directory. |
| `sheet` | Exact raw worksheet name or the raw TSV `plate_id`. Mandatory when one file holds multiple reads. |
| `plate_id` | Unique acquisition ID, even for a reread. Defaults to reader ID1, then filename plus identifier. Duplicate IDs and duplicate file-content/sheet pairs fail. |
| `assay` | `hibit` or `viability`. Default `hibit`. Use a manifest to declare viability. |
| `cell_line` | Consistent cell-line or genotype label. Use separate groups for different labels. |
| `time_h` | Exposure duration in hours, numeric and non-negative. Leave empty if unknown. |
| `batch` | Experimental batch label. Preserved for review. No batch correction is applied. |
| `repeat_type` | `unknown`, `single`, `biological`, `technical` or `reread`. A declared repeat needs both `group` and `unit`. Unknown requires both blank. |
| `group` | Analysis group for comparable biology, time and design. Defaults to `plate_id`. Different cell-line or time entries in a shared group fail validation. Group separately for any other difference that should prevent pooling. |
| `unit` | Independent preparation ID within group. Defaults to `plate_id`. Reuse for technical wells, technical plates or repeat reads of the same preparation. |
| `pair` | An explicit match ID occurring exactly twice, for one read of each assay in the same group and unit. Otherwise leave empty. |
| `map_sheet` | A worksheet in this metadata workbook if `layout` is blank. If `layout` names an external .xlsx, this selects its map tab. Leave empty for external TSV. |
| `layout` | External TSV or Excel map path. An external workbook defaults to tab `Layout`. Leave empty for an internal map. With both map fields empty, run raw QC. |
| `plate_note` | Optional context, protocol change, measurement unit or issue. |

**Grouping is an analytical decision.** The keys `group` and `unit` govern pooling. The software cannot infer biological independence from labels. In legacy TSVs with no repeat type, explicitly supplied keys still govern aggregation. Use `unknown` until clarified.

| Actual experiment | Group and unit example | Result |
|---|---|---|
| Relationship unknown | Leave both blank and choose `unknown` | Two separate reports within one HTML file, no pooled dose estimate |
| Independent preparations | Same group `KO_18h`, different units `U1` and `U2` | Two unit estimates per treatment, where measured |
| Two technical plates or two reads | Same group `KO_18h` and same unit `U1` | One median across the contributing wells and reads |
| Two biological preparations with duplicate plates | Four rows, units `U1,U1,U2,U2` within one group | Two equally weighted unit estimates |
| Different cell lines or times | Separate groups, e.g. `KO_18h` and `WT_18h` | Separate summaries and PCA |
| Paired HiBiT and viability | One row of each assay, same group, unit and pair `Pair01` | Joined by pair, role, compound and dose, independent of well location |

For repeated paired experiments, give each pair a unique ID. If an assay has extra unmatched plates, leave their pair field blank. Do not duplicate a read merely to create another pair. The software assumes the viability signal increases with viability and normalises it to that assay's own DMSO mean. A different scale or direction needs separate validation.

### Well fields

| Field | What to enter |
|---|---|
| `well` | Required destination address. A1 and A01 resolve to the same position. One row per address. |
| `role` | Required classification from the table below. Missing addresses are expanded as unassigned. |
| `compound` | Stable treatment ID. Use A1, A2 etc. if those names uniquely identify the compounds. If several source libraries reuse A1, use distinct IDs such as `Library1_A1` and `Library2_A1`. |
| `dose_um` | Final concentration in µM, numeric only. Example 250 nM becomes 0.25. Leave vehicle dose blank or use 0. No textual units or decimal commas. |
| `source_plate`, `source_well` | Optional source IDs from the transfer record. They are audit fields. They do not replace the compound key. |
| `well_note` | Optional single-line explanation of unexpected contents, exclusions or dispensing problems. |

| Role | Interpretation |
|---|---|
| `dmso` | Only verified vehicle controls. Every numeric DMSO signal contributes to the denominator. |
| `sample` | Test compound. Requires compound and positive dose. Eligible for curves and PCA. |
| `control` | Control compound series. Requires compound and positive dose. Summarised separately and excluded from sample PCA. |
| `positive` | One named low-signal condition for Z′. All wells must have the same compound and dose for Z′. Multiple conditions suppress Z′. |
| `blank` | Known blank or no-cell well. Retained for inspection, without automatic subtraction. |
| `exclude` | Keep raw record and QC. Omit from normalisation, matched comparisons and treatment statistics. Document the reason. |
| `unassigned` | Unknown contents. Leave compound and dose empty. A numeric reading may be expressed as % DMSO if controls are confirmed. It never contributes to a compound profile. |

### TSV examples and visual editing

[Example study](../examples/study.tsv) and [example map](../examples/layout.tsv) use tab separators. The study is runnable against the artificial workbook. The map can also be passed directly using `--layout`. Identifiers are case-sensitive. Use printable labels and avoid leading `=`, `+`, `-` and `@`. Keep paths, labels and notes free of tabs and newlines.

The offline **Layout editor** holds a draft separately for each selected acquisition. Choose a role and select wells by clicking a corner and Shift-clicking the opposite corner, or type inclusive ranges separated by spaces. For a 96-to-384 transfer, select a single confirmed concentration region, choose the appropriate source-ID convention and enter that dose. Repeat for other concentrations. A manual ID applies one identical treatment to every selected well. Undo reverses the last assignment. Download each draft TSV before closing the page. Reopen a saved TSV by using it as an analysis input on the next run. No draft changes the displayed results.
