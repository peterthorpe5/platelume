# Operating guide

## Input paths

Choose exactly one input mode. The analysis never edits its inputs or overwrites an existing results folder. Stage files are made beside the target and renamed into place only on success. An input or validation error returns exit code 2. Exit code 0 means the report was written. A missing or ambiguous map on any acquisition stops the study before calculations or publication. Review the QC notes on successful runs.

| Option | Meaning |
|---|---|
| `--input FILE [FILE ...]` | One or more raw .xlsx or .tsv files. Requires `--layout`. Reads all recognised acquisitions as HiBiT and applies the n1/n2 rule where eligible. Keep the protocol and layout files out of any wildcard. |
| `--manifest FILE` | Study .tsv or Excel workbook with a Plates tab. See [metadata](METADATA.md). Allows multiple assays, per-plate layouts and repeat designs. |
| `--demo` | Generate and analyse four pairs of artificial plates, seed 42. The generated files are in `synthetic/`. |
| `--output-dir DIR` | Required new directory. Quote paths that contain spaces or parentheses. |
| `--reference FILE` | Separate .xlsx containing one consistent HiBiT settings table. Optional with raw or manifest input. |
| `--title TEXT` | Name the study on the report. |
| `--verbose` | Include additional log information and exception traces for input errors. |
| `--help`, `--version` | Show options or installed version and exit. |

### Layout options with direct input

Use `--layout FILE` to apply the same complete, confirmed map to every acquisition in `--input`. The file must be a TSV or an XLSX containing a `Layout` tab. Each well has an explicit role. Use `--manifest` for different maps, explicit units and multiple assays.

```bash
python -m platelume --input examples/synthetic_endpoint.xlsx \
  --layout examples/layout.tsv --output-dir runs/example
```

`--version` and `--help` display version and argument help. Input modes are mutually exclusive. The `--demo` option creates a self-contained synthetic study and cannot use a separate reference.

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

- **Map unknown.** Get the transfer record first. Use the app’s File guide to download a blank TSV. Fill all roles, IDs and concentrations, save it beside your exports and run with a new destination.
- **Protocol reference differs.** Inspect the individual settings. Recorded instrument settings take precedence. Check for a changed read method or gain before comparing plates.
- **Duplicate acquisition.** Remove repeated copies of the same export. For legitimately reused reader IDs, use a manifest with unique `plate_id` labels. Duplicate file contents plus sheet are deliberately rejected.
- **Analysis stopped.** Check the mapped DMSO count, unreadable values and denominator. Review the plate before changing any QC threshold. Verify the full-precision mean of the numeric DMSO rows is 100% after normalisation.
- **No PCA.** Check `pca_audit.tsv`, group definitions and missing concentrations. One raw number per well is insufficient.
- **Empty browser preview.** Save the HTML locally and open in a current browser with JavaScript enabled. Some mail and file previews suppress scripts. No external assets are fetched.
- **Many plates.** The application holds the study and embedded data in memory. The number of pairwise comparisons grows quadratically. Split very large projects by independent experiment or comparable group, retaining all matched pairs and units within a run.
- **Unexpected assay direction.** The viability interpretation assumes higher raw readings indicate higher viability. For inverse assays or an unconfirmed measurement scale, confirm the assay definition before pairing.

A replay from `study.tsv` uses expanded maps. Supply the same `--reference`, title and non-default QC options again. All input and output fingerprints are available for comparison. Timestamps, report metadata and input paths can change on rerun.
