# Validation and development

## Local release check

Version 0.1.0 was checked on Linux with Python 3.12.16. The test environment used NumPy 2.3.5, SciPy 1.17.0, openpyxl 3.1.5, defusedxml 0.7.1, pytest 9.2.0, coverage.py 7.18.0 and Ruff 0.17.7. A separate installation of the built wheel used the dependency versions listed in [wheel_environment.txt](../validation/wheel_environment.txt).

| Check | Local result |
|---|---|
| Tests excluding the seven end-to-end cases | 140 passed, including focused unit, component and numerical regression checks |
| Full suite with Chromium enabled | 147 passed, including all seven end-to-end cases |
| Package Python statements | 830 of 830 exercised |
| Package Python branches | 360 of 360 exercised |
| Formatting and lint | Ruff checks passed, 100-character line limit, Google docstring convention |
| Batch | Six inputs containing 48 plates. All 18,432 physical wells retained and all 1,128 same-assay comparison pairs checked for presence. Plate-specific scaling verified across all 48. |
| Independent install | Wheel installed in a clean virtual environment. Dependency check passed. The demonstration and both example metadata formats ran outside the checkout. The Excel and TSV examples gave byte-identical well, dose and curve tables. |
| Interactive report | Script syntax check and three Chromium tests with network access disabled. Raw plate, missing analysis states, downloads, linked PCA, dose views, filters, navigation, map editor and mobile width checked. |

See [unit output](../validation/unit.txt), [full output](../validation/full.txt), [test inventory](../validation/test_inventory.txt), [coverage data](../validation/full_coverage.json) and [lint output](../validation/ruff.txt). The coverage percentage describes Python code in `platelume`. JavaScript, CSS, shell and configuration files are outside the Python coverage denominator. Browser tests check behaviour without claiming JavaScript line coverage.

The release includes a [GitHub Actions workflow](../.github/workflows/ci.yml) for Linux and macOS. Local results do not establish that the hosted workflow or other operating systems have run. No repository or package registry publication is necessary for installation.

## Reproduce the checks

From the checkout, activate the intended Python environment. Quoted extras work with zsh on macOS.

```bash
python -m pip install -e '.[test,browser]'
python -m playwright install chromium
python -m pip check
ruff check .
ruff format --check .
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m coverage run -m pytest -q -m 'not e2e'
python -m coverage report --fail-under=95
export PLATELUME_BROWSER=1
python -m coverage run -m pytest -q
python -m coverage report --fail-under=95
python -m coverage html
python -m pytest -q -m regression
python -m pytest -q -m e2e
python -m build
```

`PYTEST_DISABLE_PLUGIN_AUTOLOAD` avoids unrelated global pytest extensions. The tests rely only on pytest's own fixtures. If Chromium is already installed, set `PLATELUME_CHROMIUM` to its executable path. With `PLATELUME_BROWSER` unset, the three browser cases skip and the remaining tests still run. For an isolated smoke test, install the resulting wheel in a clean environment, leave the project directory and run `platelume --demo --output-dir smoke`.

## Numerical and workflow checks

- The synthetic endpoint workbook stores the two acquisitions in reverse order and uses deliberately misleading protocol suffixes. The correct gain and focal settings must follow Test ID. Reading a missing or ambiguous raw grid must fail.
- One synthetic plate includes a block of eight low readings. The regression test expects the exact addresses. Signal clipping or shifted row labels break the test.
- The known-control test uses DMSO values 99, 100 and 101 and low-reference values 9, 10 and 11. M = 100 and Z′ = 1 − 6/90. Tests cover zero, missing, overflow, a changed control dose and unequal technical replication.
- A descending logistic series checks recovery of a known 0.25 µM midpoint with non-zero bottom. A three-point series checks the observed area and the withheld midpoint. Other tests check flat, rebounding, poorly fitted and infeasible data.
- PCA tests reconstruct the standardised matrix from scores and loadings. Tests cover missing profiles, zero variance and rank deficiency. No label-based imputation is used.
- The synthetic paired study permutes plate positions independently. Matching by well would produce incorrect results. Tests check support counts and that an observed viability reduction stays visible alongside the primary response.
- Browser tests select a rectangle by Shift-click, undo it, assign source positions, export a map and parse it through the Python reader.

## Before routine use

Software verification does not validate an assay. Confirm each new export structure against the original workbook. Recalculate at least one denominator and a sample percentage independently. Confirm layouts with a second person, including boundary positions and control titrations. Agree QC limits and unit definitions before interpreting hits. Compare representative good and failed plates with established laboratory results. Check the direction of viability signal before using that flag.

## Module guide

| Module | Responsibility |
|---|---|
| `io.py` | Validated Excel and TSV import, metadata parsing, safe tabular export and SHA-256 |
| `design.py` | Maps, source transfer orientation, study groups, pairing and experimental units |
| `qc.py` | Advisory limits, reference comparison, plate and well metrics, spatial summaries and correlations |
| `profiles.py` | Technical aggregation, viability matches, dose summaries, four-parameter fit and PCA |
| `pipeline.py` | Analysis orchestration, provenance, result tables and self-contained HTML |
| `demo.py` | Deterministic artificial study generator |
| `cli.py` | Named options, error reporting and staged delivery |
| `assets/` | Local HTML, CSS and SVG-based JavaScript visualisations |

To add a reader, implement a keyword-only converter that emits one `Read` per acquisition with canonical addresses, a raw token and a source coordinate for every position. Add a synthetic example with reordered sheets, missing tokens and an ambiguous matrix. Extend `read_file` dispatch, then verify the unchanged downstream analysis on the same signals in both formats. Keep actual laboratory files and private result reports outside the source tree.
