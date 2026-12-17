# Offline browser application

## Import

Download `PlateLume.html` and open it locally in a current desktop browser. The release was tested in Chromium with the network disabled. Preview panes in email, file sharing and chat applications can suppress scripts. Use a full browser window. No login, local web server or remote service is needed.

**Try the paired demo** calculates a fresh eight-plate analysis from embedded synthetic tables. It uses the default thresholds. **File guide and templates → Load both** fills the two input boxes with a smaller artificial Excel example. Click **Analyse study** to test it with your chosen QC limits. Both are labelled synthetic.

For your data, start with **Clear** and the [metadata guide](METADATA.md).

1. Drag a study workbook or shared map into **Metadata**. For external layouts add all of them here as well. Alternatively choose files. A shared workbook needs a `Layout` tab. A manifest workbook needs `Plates` and its named map tabs or external references.
2. Put one or more unedited reader files in **Reader exports**. You can remove individual entries. Choose distinct base filenames across the study. For a multi-read file, a manifest explicitly selects one sheet per row.
3. Alternatively choose **Use folder paths**. Grant the file picker access to the study folder, then enter one path per line. If the folder is `Study A`, both `reads/day1.xlsx` and `/Users/research/Study A/reads/day1.xlsx` work. The app matches the path within the granted folder. It cannot verify the parent path above that folder or read an arbitrary typed path. A browser may describe the folder selection as an upload. Processing remains local. Use the Python CLI for unrestricted filesystem paths.
4. Set the optional title, HiBiT reference workbook and QC thresholds. Click **Analyse study**. Every selected acquisition must pass the control and map requirements. If a run stops, fix the original metadata, remove the old file from the selection, and add its corrected copy. The report layout editor is only available after a valid analysis.
5. Check the assumptions banner and the number of normalised plates. Use **Save HTML report** to download the results before returning to the file form. The report has its own interactive scripts and data. It can be moved independently of the app. Reloading the app discards working selections.

## Explore the report

| View | What to do |
|---|---|
| Plate view | Select an acquisition and change between raw signal, % DMSO and layout. Hover to inspect, click to pin, use the arrow keys on the map, or choose a flagged well. The report initially selects the most flagged plate. Open an assigned compound's dose profile from the detail card. |
| Study overview | Inspect response by concentration. Select group and assay, search or order compounds, and click a cell to open its dose profile. The red underline and asterisk mark low matched viability. Select an acquisition thumbnail to inspect its normalised map. |
| Compare reads | Select a same-size, same-assay pair. Hover for both readings. Click a point for its position on the second plate. Address matching and matched-treatment comparisons answer different questions. |
| Dose response | Select the compound and assay. Inspect individual matched viability signals, observed means, between-unit SD, support counts and fit status. A dashed line connects observations when the fit is withheld. |
| PCA | Choose the group and assay. Hover to identify a compound or click a point to inspect its original profile. Review excluded compounds and dose loadings. |
| Wells | Sort, search and filter well-level records. Select an address to pin it on the plate. The download contains all filtered rows across pages. |
| Layout editor | Edit a draft of the current map. Click a well and Shift-click another to select a rectangle. Enter a confirmed ID and concentration for a treatment. Undo if needed, download the TSV and rerun with that edited layout. Results and the saved report remain unchanged by draft edits. |
| Methods & data | Review settings, interpretation and SHA-256 input fingerprints. Download each populated TSV, the selected layout, or the run record in JSON. |

Raw colours share limits within an assay. Normalised heatmaps use a fixed 0–150% display scale. The original values remain available in tables and downloads. The overview limits the visible heatmap to 500 profiles and approximately 25,000 cells. Filter to a smaller selection or download `doses.tsv` for the full data.

## Portability and limits

The app contains browser-native JavaScript for XLSX and TSV input, validation and statistics. It builds the same report template used by Python. The two numerical implementations are checked against the same synthetic data. The [methods guide](METHODS.md) identifies differences in numerical solvers. Use Python for scripted batches, fixed analysis environments and complete result folders with checksums.

The browser requires working local File, Web Crypto, DOMParser and DEFLATE support. It accepts UTF-8 TSV and ordinary unencrypted XLSX using standard worksheet parts. It reads cell values directly. It does not execute macros, calculate formulae or reproduce Excel display formatting. Keep all identifiers as text. If an export relies on formulae, supply the reader’s original numeric grid. If a reader uses a different format, convert it to the documented long TSV without changing the measurements.

The app limits individual input files to 64 MiB, each workbook to 4,096 entries and 128 MiB uncompressed, and each part to 32 MiB. Excel sheets are limited to 5,000 rows and 256 columns. All data and report content must fit in browser memory. For very large batches use Python and split independent studies where appropriate. Pairwise comparisons grow quadratically.

There are no remote libraries, trackers or cloud requests. The saved report includes raw and normalised measurements, metadata, notes, filenames and hashes. Share it using the same controls as the source data.
