# Software verification

PlateLume 0.2.0 was verified on Linux with Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0, openpyxl 3.1.5 and defusedxml 0.7.1. Browser tests used Playwright 1.62.0 with Chromium 158.0.8127.0 in offline mode. Static checks used Ruff 0.17.7. The source includes a CI workflow for additional Python versions and macOS. Those remote jobs have not been run as part of this release.

| Check | Recorded result |
|---|---|
| Unit, component and numerical regression tests excluding end-to-end cases | 190 passed. 937 Python statements and 404 branch destinations covered. |
| Full suite with browser checks | 201 passed. 100% combined statement and branch coverage. |
| Offline browser automation | Seven tests cover the app and report. They include drag and drop, pasted paths, overrides, input refusal, linked plots, plate interactions, export, text escaping, templates, mobile width and reopening the standalone HTML. |
| Paired artificial study | Eight reads, 3,072 wells, four units, two assays and 1,408 treatment pairs. Profiles use realigned treatment IDs after different position permutations. |
| Raw batch | Six files with eight acquisitions each. Both editions were checked with 18,432 physical wells, all 1,128 same-assay plate pairs, and the expected normalised B2 reading on each plate. |
| Real reader format | An unfinished two-read 384-well lab workbook was refused by the CLI and browser. No real treatment assignments or response estimates were generated. These private inputs are excluded from the distribution. |
| Installation | Installed the wheel into a fresh virtual environment, checked dependencies, ran both example designs and rebuilt the app outside the source directory. The rebuilt file matched the distributed HTML byte for byte in that environment. |

See the [unit log](../validation/unit.txt), [full suite](../validation/full.txt), [inventory](../validation/test_inventory.txt), [unit coverage](../validation/unit_coverage.json), [full coverage](../validation/full_coverage.json), [style checks](../validation/ruff.txt) and [installed package check](../validation/wheel_environment.txt). Coverage.py measures the Python package, including its browser builder. The percentage does not cover JavaScript, markup, shell or configuration. Browser behaviour is verified separately.

## How to reproduce

Run from the extracted project with a recent Python 3.12 environment. The browser and its system dependencies must be available to run the complete suite.

```bash
python -m pip install ".[test,browser]"
python -m playwright install chromium
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ruff check .
ruff format --check .
python -m coverage run -m pytest -q -m "not e2e"
python -m coverage report --fail-under=95
export PLATELUME_BROWSER=1
python -m coverage run -m pytest -q
python -m coverage report --fail-under=95
python -m coverage html
```

With an existing Chromium binary, set `PLATELUME_CHROMIUM` to its full path. Without `PLATELUME_BROWSER=1` the browser tests are explicitly skipped. To run only selected checks use `python -m pytest -m regression` or `python -m pytest -m e2e` after setting the browser variables. The test suite uses temporary directories. It never requires a laboratory workbook.

Build fresh application and distribution files from the versioned assets and fixtures. Use an unused destination for the app.

```bash
python -m platelume.web --examples-dir examples --output PlateLume_rebuilt.html
python -m build --outdir release
```

The builder embeds only the two named example workbooks, generated demonstration TSVs, shared eligibility definitions, default policy and local browser assets. Keep the official synthetic workbooks in `examples`. Substituting private files would embed them in the distributed app.

## Regression design

- A simple plate with controls 99, 100 and 101 checks a denominator of 100, control CV of 1%, log ratios, raw statistics and Z′ against independently specified numbers.
- Failures include missing, non-finite or zero concentrations, invalid roles, conflicting vehicle names, duplicate or omitted addresses, bad worksheet selection, unusable DMSO references, and invalid plate two in an otherwise valid study. No calculations are run before all plates pass the design check.
- Repeat tests cover provisional n1/n2 detection, similar strings that must stay separate, mismatched conditions or batches, explicit technical collapse and replay of an assumed design. Missing signals are tested independently of missing assignments.
- Numerical tests check technical medians, equal weighting of biological units, pairing and missing partners, log-dose integration, a known logistic midpoint, non-decreasing profiles, rebound and insufficient dose coverage. PCA tests include reconstruction, incomplete profiles, zero variance and rank deficiency.
- Two synthetic studies are reanalysed in Python and JavaScript. Tests compare every field on every row of each result table. Categorical values and counts must match exactly. Numeric comparisons use a relative or absolute tolerance of 10⁻⁸, relaxed to 5 × 10⁻⁶ for curve rows because the solvers differ. The paired study produced the same accepted and withheld fit classifications in both editions. Near acceptance boundaries small numerical differences may alter a decision.
- The browser tests use the same local assets as the shipped application. They exercise real file selection, an actual drop event, an untrusted label containing a script tag, portable downloads, layout changes, undo, data filtering, linked plates and PCA drill-down. A failed second import cannot expose a previous report.

## Maintaining the software

| Module | Responsibility |
|---|---|
| `io.py` | Excel and TSV import, spatial addressing, raw token handling, safe tabular export and SHA-256 |
| `design.py` | Map validation, repeat decisions, acquisition selection and pairing. The internal transfer helper produces draft source positions only. |
| `qc.py` | Review policy, protocol checks, normalisation, spatial statistics and concordance |
| `profiles.py` | Unit medians, matched viability, dose summaries, guarded logistic fits and PCA |
| `pipeline.py` | Preflight, result tables, replay maps, provenance, checksums and standalone report renderer |
| `demo.py` | Deterministic synthetic paired study |
| `cli.py` | Named options, error handling and staged result publication |
| `web.py` | Portable app builder and shared schema export |
| `assets/reader.js`, `assets/design.js` | Local Excel and TSV parsing, metadata and control guards |
| `assets/analysis.js`, `assets/models.js` | Browser statistics, dose profiles, bounded nonlinear regression and one-sided Jacobi SVD |
| `assets/app.*`, `assets/report.*` | Import UI, portable HTML generation, report interaction and SVG visualisation |

For a new reader, emit one `Read` per acquisition with canonical addresses, raw tokens and source coordinates. Test reordered sheets, invalid grids and missing signals. Implement the equivalent browser reader and add a cross-engine fixture. When changing a statistic, update its definition, independent numerical checks, browser counterpart and interpretation guide. Rebuild the app before distributing changes.

## Before routine use

For each new instrument export, compare individual positions and a plate denominator with the source. Confirm control identity, exposure, randomisation and independent units with the laboratory. Check that viability signal increases with viability. Evaluate representative good and failed plates and agree review thresholds. Software checks establish implementation behaviour. They cannot establish that the lab's plate map is accurate or that a change in luminescence represents a mechanism of action.
