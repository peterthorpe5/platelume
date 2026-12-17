# PlateLume 0.2.0

PlateLume analyses 96- and 384-well endpoint reader exports. It runs either in a local browser or as a Python package. Both editions require a complete well map before any analysis. Both produce a portable, interactive HTML report.

**Start with [the offline app](PlateLume.html)**. Download the file and open it in a current desktop browser. If viewing this repository on GitHub, save the raw file first. No server, Python installation or internet connection is needed for the app.

## First run

1. Click **Try the paired demo**. The app calculates results from eight artificial 384-well plates with HiBiT and matched viability readings.
2. Open **Study overview**. Choose an assay, filter by compound and click a coloured cell to inspect a dose series. Select a small plate to inspect the individual wells.
3. Click **Save HTML report**. Open the saved file independently. Under **Methods & data**, download the run record, well map or full-precision TSV tables.
4. Choose **Study files** to return. Under **File guide and templates**, choose **Load both** for an Excel import test or download blank 96- or 384-well maps.

For real work, drop the metadata and the raw files into their respective boxes. **Use folder paths** supports paths within a folder you select. The browser requires access to that folder first. The command line accepts direct filesystem paths.

## What the lab must provide

- Keep the reader export unchanged. Supply a separate Excel workbook or TSV metadata file. Identify the exact sheet for each acquisition.
- Mark every physical destination well. Set each confirmed DMSO vehicle well to `dmso`. Each plate needs a positive DMSO mean and at least three numeric DMSO readings by default. No position or signal threshold identifies vehicle wells.
- Enter a stable `compound` ID and a positive numeric `dose_um` for every `sample`, `control` and `positive`. Enter micromolar values without units in the cells. Use `blank` for known blanks and `exclude` for deliberate exclusions. An incomplete map blocks the entire study.
- A matching undeclared n1/n2 pair is provisionally treated as two independent biological units. The report labels the assumption. Confirm the design with `repeat_type`, `group` and `unit`. Unknown randomisation is treated as non-randomised and flagged.

Use [the metadata guide](docs/METADATA.md) for exact fields and examples. The synthetic assignments in [the completed workbook](examples/synthetic_metadata.xlsx) belong only to [the synthetic reader file](examples/synthetic_endpoint.xlsx).

## Python quick start

Python 3.10 or newer is required. Run these commands in the extracted project directory. Use a new output folder for every run.

```bash
conda env create --file environment.yml
conda activate platelume
python -m pip install --no-deps .
python -m platelume --version
python -m platelume --demo --output-dir runs/paired_demo
python -m platelume --manifest examples/synthetic_metadata.xlsx --output-dir runs/excel_demo
```

The Python report is `index.html` in the chosen output directory. With an existing Python environment, `python -m pip install .` installs the package and dependencies. The bundled wheel can also be installed with `python -m pip install dist/platelume-0.2.0-py3-none-any.whl`. The shell launcher `bash START_HERE.sh` runs a timestamped synthetic study with no arguments, or passes named options to the Python CLI.

For a common design across raw files, use a shared layout. The following example uses the included artificial reader.

```bash
python -m platelume --input examples/synthetic_endpoint.xlsx \
  --layout examples/layout.tsv --output-dir runs/shared_layout
```

For different layouts, repeat structures, conditions or assay types, use a manifest. Each row selects one acquisition.

```bash
python -m platelume --manifest examples/study.tsv \
  --title "Three-dose example" --output-dir runs/three_doses
```

A typical full-path command with an optional settings reference looks like this.

```bash
python -m platelume --manifest "/path/to/metadata.xlsx" \
  --reference "/path/to/protocol.xlsx" --output-dir "/path/to/results/new_run"
```

## Reading the output

Open the [browser guide](docs/BROWSER.md) for interactive navigation and downloads. The [operating guide](docs/OPERATIONS.md) covers input formats, options, batch processing and the results catalogue. The [methods](docs/METHODS.md) explain the statistics and fit eligibility. See [validation](docs/VALIDATION.md) for tests, coverage, browser checks and build instructions.

A value of 100% equals the mean of the numeric DMSO wells on that plate. The tool flags unusual values and retains them unless explicitly excluded. Low luminescence can have several causes. Check viability and well position before interpreting a response. Three concentrations yield observed summaries, with the four-parameter fit withheld. PCA is available only for sufficiently complete and variable profiles.

## Upgrading from 0.1.0

The previous raw-only analysis route and transfer shortcuts have been removed. Provide `--input` with `--layout`, or `--manifest` with mapped rows. Use the browser's blank TSV downloads for a new design. Replace any `unassigned` entries in older maps. For old designs with unknown repeats, set `repeat_type=single` and leave group and unit blank to keep n1/n2 separate. The earlier reports are snapshots and remain unchanged.

The standalone application and the package contain synthetic data only. A generated report contains experimental measurements, identifiers and notes. Handle it as research data.
