# Operating guide

## Input paths

Choose exactly one input mode. The analysis never edits its inputs or overwrites an existing results folder. Stage files are made beside the target and renamed into place only on success. An input or validation error returns exit code 2. Exit code 0 means the report was written. Check the individual plate statuses for blocked or raw-only analyses.

| Option | Meaning |
|---|---|
| `--input FILE [FILE ...]` | One or more raw .xlsx or .tsv files. Reads all recognised acquisitions and treats each independently as HiBiT. Keep the protocol and layout files out of any wildcard. |
| `--manifest FILE` | Study .tsv or Excel workbook with a Plates tab. See [metadata](METADATA.md). Allows multiple assays, per-plate layouts and repeat designs. |
| `--demo` | Generate and analyse four pairs of artificial plates, seed 42. The generated files are in `synthetic/`. |
| `--output-dir DIR` | Required new directory. Quote paths that contain spaces or parentheses. |
| `--reference FILE` | Separate .xlsx containing one consistent HiBiT settings table. Optional with raw or manifest input. |
| `--title TEXT` | Name the study on the report. |
| `--verbose` | Include additional log information and exception traces for input errors. |
| `--help`, `--version` | Show options or installed version and exit. |

### Layout options with direct input

`--layout FILE` accepts a single external TSV or the `Layout` tab of an .xlsx. Alternatively, assign confirmed DMSO addresses with `--dmso-wells`. For a verified 96-to-384 transfer, add `--pattern blocks` or `--pattern interleaved` and **all three** of `--top-left-um`, `--bottom-left-um` and `--bottom-right-um`. The control region is reserved. DMSO overlap with a sample raises an error. Use explicit maps for mixed, rotated or irregular transfers.

The following command is solely for the **fictional workbook**. Use it to see how a map can be prepared and verified. It leaves the rest of the control region unassigned. The full example Excel metadata also defines the control series.

```bash
platelume --input examples/synthetic_endpoint.xlsx \
  --pattern blocks --top-left-um 10 --bottom-left-um 5 --bottom-right-um 2.5 \
  --dmso-wells A13:H13 --output-dir runs/block_example
```

| Pattern | Top left | Top right, reserved | Bottom left | Bottom right |
|---|---|---|---|---|
| Contiguous blocks | A1–H12 | A13–H24 | I1–P12 | I13–P24 |
| Interleaved, one-based row and column parity | odd, odd | odd, even | even, odd | even, even |
| Destination of source A1 in blocks | A1 | A13 | I1 | I13 |
| Destination of source A1 interleaved | A1 | A2 | B1 | B2 |

The automatic transfer assigns source IDs A1–H12. Check that each position contains an actual sample. Save the expanded maps and adjust controls or exceptions before final analysis. The visual editor and CLI are independent ways to create a TSV. The generated study table always points to the exact maps used for that run.

### Thresholds

| Flag | Default | Valid setting |
|---|---:|---|
| `--min-dmso` | 3 | Integer ≥ 2 |
| `--cv-limit` | 20 | Positive percentage |
| `--edge-limit` | 20 | Positive absolute percentage |
| `--z-limit` | 0.5 | Z′ threshold ≤ 1 |
| `--robust-limit` | 3.5 | Positive absolute robust z |
| `--low-fraction` | 0.10 | Fraction strictly between 0 and 1 |
| `--viability-floor` | 70 | Positive percentage of that plate's own DMSO mean |

All values must be finite. Record the chosen limits before comparing experiments. For example, `--low-fraction 0.05` means 5% of the raw median. `--viability-floor 80` means 80% of the matched viability vehicle signal. The settings used are saved in `run.json`.

## Reader files

The .xlsx importer expects a rectangular matrix with column headers 1–12 or 1–24 and row labels A–H or A–P. It locates the header dynamically. The PHERAstar-style `Raw Data` marker must be within three rows above it. If raw markers are present, unmarked non-endpoint worksheets such as layouts are ignored. A file with no markers can contain labelled generic numeric grids. Keep only measurement grids in such files. Multiple raw grids on one sheet are rejected. Formulae are never evaluated. Embedded protocols are matched by Test ID. Numeric-looking dates or region-specific formatted strings should be exported as plain numeric values. Worksheet limits are 5,000 rows and 256 columns. Larger tidy inputs should use TSV.

For other readers, provide one tab-separated row per well with header `well`, `raw` and optionally `plate_id` and `size`. Use exactly 96 or 384 rows per acquisition, or include `size` on every row for incomplete plates. Provide `plate_id` for multiple acquisitions in one TSV. Supply `sheet` equal to that raw plate ID in a manifest. Use a decimal point without thousands separators. Sparse plates are expanded to their complete shape. Duplicate addresses fail. A three-line extract for a 96-well input is shown below.

```text
well	raw	plate_id	size
A1	41000	P01	96
A2	OVER	P01	96
A3	0	P01	96
```

Empty cells, NA, N/A, NaN, ND, #N/A and a single dash are treated as missing. OVER, SAT, OVR and greater-than prefixes are flagged as overflow. Non-finite, unreadable, underscored or implausibly scaled numbers, with absolute value above 10⁴⁰ or nonzero and below 10⁻³⁰, are invalid. Raw text is retained with its address. Text beginning with formula-like characters is prefixed with an apostrophe in TSV output for spreadsheet safety.

## Results catalogue

Blank numeric cells indicate undefined or unavailable results. Each populated table is written as UTF-8 TSV and embedded in `index.html`. Empty analyses omit their TSV. The HTML shows why data-dependent views may be unavailable. Use TSV for full precision. Plots round labels for display, and normalised map colours saturate above 150%.

| File | Row and interpretation |
|---|---|
| `plate_qc.tsv` | One acquisition. Source sheet, design, valid count, distribution, edge shift, control statistics, Z′, denominator, status and warnings. |
| `wells.tsv` | One physical position. Raw value or invalid token, source cell, well map, robust scores, relative values, flags and pairing status. |
| `protocols.tsv` | One row per acquisition and setting. Recorded and reference fields plus comparison flags. |
| `spatial.tsv` | One row per row, column, edge class or contiguous quadrant. Summaries use numeric raw signals. |
| `agreement.tsv` | Pairs of acquisitions. `address` gives raw units, `treatment` gives percentage points. The HTML summary displays the first 500 table rows. |
| `paired.tsv` | One matched or unmatched role, compound and concentration per pair. Includes medians and well counts for both assays. |
| `units.tsv` | Technical well count, valid count, number of acquisition IDs, median % DMSO and within-unit SD. |
| `doses.tsv` | One group, assay, role, compound and concentration. Mean across units, sample SD, range, pair status and support. |
| `curves.tsv` | Observed range, minimum, rebound, log-area mean, trend, fit status and any supported parameters. |
| `pca_scores.tsv` | One complete sample compound per eligible group and assay. PC1 and PC2 plus mean across variable features. |
| `pca_loadings.tsv` | One retained dose per analysis, with feature centre, scale and component coefficients. |
| `pca_audit.tsv` | Completeness, excluded compounds, variable dose count, status and explained variance. |
| `study.tsv` and `maps/` | Replayable input manifest and complete map per read. Paths point to the original reader files. Keep the directory structure or update them. |
| `run.json` | Input SHA-256 fingerprints, reference filename, package versions, timestamp, thresholds, title and populated tables. |
| `checksums.tsv` | SHA-256 digest of each result file except this list itself. |

## Reruns and troubleshooting

- **Map unknown.** Start with raw QC. Copy the map from `maps/` or download it from the editor. Complete it using the transfer record. Update the paths in a copy of the study table and rerun with a new destination. Preserve the original output for audit.
- **Protocol reference differs.** Inspect the individual settings. Recorded instrument settings take precedence. Check for a changed read method or gain before comparing plates.
- **Duplicate acquisition.** Remove repeated copies of the same export. For legitimately reused reader IDs, use a manifest with unique `plate_id` labels. Duplicate file contents plus sheet are deliberately rejected.
- **Blocked.** Check the mapped DMSO count, unreadable values and denominator. Review the plate before changing any QC threshold. Verify the full-precision mean of the numeric DMSO rows is 100% after normalisation.
- **No PCA.** Check `pca_audit.tsv`, group definitions and missing concentrations. One raw number per well is insufficient.
- **Empty browser preview.** Save the HTML locally and open in a current browser with JavaScript enabled. Some mail and file previews suppress scripts. No external assets are fetched.
- **Many plates.** The application holds the study and embedded data in memory. The number of pairwise comparisons grows quadratically. Split very large projects by independent experiment or comparable group, retaining all matched pairs and units within a run.
- **Unexpected assay direction.** The viability interpretation assumes higher raw readings indicate higher viability. For inverse assays or an unconfirmed measurement scale, keep the raw QC separate until the assay definition has been checked.

A replay from `study.tsv` uses expanded maps. Supply the same `--reference`, title and non-default QC options again. All input and output fingerprints are available for comparison. Timestamps, report metadata and input paths can change on rerun.
