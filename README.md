# PlateLume

**Endpoint luminescence analysis for 96- and 384-well plates**  
Version 0.1.0 · Python 3.10+ · Offline HTML · TSV results

Start with the reader export alone for raw quality control. Add a map of the **destination wells** to normalise each read against its own mean DMSO signal. A study table tells PlateLume which reads are technical repeats, which are independent preparations and which have a paired viability measurement.

**For the lab** — [What we need with each plate](docs/METADATA.md). Send the original files and the completed metadata workbook. Leave unknown roles unassigned. Never estimate DMSO positions from signal intensity.

| Task | Guide |
|---|---|
| Install, inspect a reader export, run a study | [Quick start](#quick-start) |
| Complete a plate map, group repeats and pair assays | [Excel and TSV specification](docs/METADATA.md) |
| Understand every flag, endpoint and model | [Methods and interpretation](docs/METHODS.md) |
| Look up command options, outputs and common errors | [Operating guide](docs/OPERATIONS.md) |
| Run tests, check the wheel or extend the software | [Validation and development](docs/VALIDATION.md) |

## Quick start

On a Mac or Linux machine, open a terminal in this extracted folder. The Conda file installs the scientific tools and test dependencies. The second step installs PlateLume from this checkout.

```bash
conda env create --file environment.yml
conda activate platelume
python -m pip install --no-build-isolation --no-deps -e .
python -m pip check
bash START_HERE.sh --demo --output-dir runs/paired_demo
open runs/paired_demo/index.html
```

On Linux use `xdg-open` in place of `open`. A report is a standalone file. Open it in a browser with JavaScript enabled. It needs no server or internet connection. The analysis tables also work independently. Use a fresh output path every time.

For a standard Python virtual environment, use these commands instead of Conda.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
platelume --version
platelume --demo --output-dir runs/first
```

The release ZIP also includes a wheel. To install that build, use `python -m pip install dist/platelume-0.1.0-py3-none-any.whl`. The source checkout contains the examples, manual and test suite. The installed wheel contains the analysis code, the example generator and report assets.

### Check two worked examples

1. The `--demo` run produces eight artificial 384-well plates with different placements in the two assays. Expect 3,072 wells, 1,408 paired treatment observations and 41 PCA points per assay. In Dose response, select Demo-05. The high-dose viability signal falls, even though the HiBiT curve fits closely. Click a PCA point to inspect its profile.
2. Run the two synthetic Excel acquisitions and their completed metadata workbook. They illustrate a three-dose transfer and a separate control series. The simulated layouts are **examples only**. Both are deliberately artificial.

```bash
platelume --manifest examples/synthetic_metadata.xlsx \
  --title "Synthetic three-dose transfer" --output-dir runs/three_doses
```

Expect DMSO means of 10,097 and 20,097 reader units. The two plates share a group but have separate unit IDs. Each of 96 samples has three concentrations. The software withholds the four-parameter fits. For these examples, only synthetic inputs are packaged.

### Process your own exports

```bash
platelume --input raw/plate_01.xlsx raw/plate_02.xlsx \
  --reference protocol.xlsx --output-dir runs/raw_qc
```

Each acquisition is handled separately. Check the number of reads and reader identifiers, open **Compare reads**, and inspect **Wells** for missing or extreme values. Optional `--reference` compares settings with the embedded protocol. Keep separate protocols out of the `--input` list.

Once the layout is confirmed, run a study from Excel or TSV.

```bash
platelume --manifest metadata.xlsx --reference protocol.xlsx \
  --title "HiBiT screen" --output-dir runs/mapped
```

For a shared layout, `platelume --input raw/*.xlsx --layout layout.tsv --output-dir runs/shared` applies the same map to all selected acquisitions. For repeated designs with independent units or paired viability, use a manifest.

### Read the output

- **Plate view** shows the read with the most flags first. Switch acquisitions at the top. Pin a well to see the source cell. Check controls and reader settings below the map.
- **Compare reads** matches raw positions, with an identity line. Confirm that the wells actually correspond before interpreting a correlation.
- **Dose response** shows individual profiles, viability observations and fit decisions. **PCA** uses compounds as observations and doses as features.
- **Wells** filters and exports the complete selection, including rows beyond the current page. **Layout editor** creates a separate TSV from confirmed positions. **Methods & data** provides every populated result table.
- Read `plate_qc.tsv` before interpreting an effect. A reduction in HiBiT alone does not establish target degradation. Review the paired viability read and control performance.

## Scope

The Excel importer supports the labelled endpoint structure illustrated by the supplied PHERAstar-style example, and explicitly labelled 8 × 12 or 16 × 24 grids. Other instruments can supply a long TSV. The tool does not infer transfer orientation, control identity, biological replication or viability chemistry. It does not process kinetic traces, mixed raw channels in one worksheet, .xls, .xlsm or vendor binary formats.

Keep experimental data out of source control. The offline report contains well-level data, plate names, annotations and source filenames. Share it only with intended recipients.
