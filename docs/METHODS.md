# Methods and interpretation

The primary endpoint is the signal reported by the reader. PlateLume does not convert luminescence into target abundance, survival, degradation rate or a mechanistic hit call. Changes in cell number, viability, loading, dispensing or detection can all affect interpretation. The [assay guide](https://www.promega.com/-/media/files/resources/protocols/technical-manuals/500/tm620-hek293-lgbit-cell-line-and-lgbit-expression-vector-protocol.pdf) discusses low-signal causes. Confirm the actual assay chemistry and independent controls in your laboratory.

## Normalisation and controls

For each acquisition, take the arithmetic mean **M** of numeric wells labelled `dmso`. Include measured zeros and any flagged numeric readings. No hidden outlier removal, clipping, blank subtraction, position correction or cross-plate rescaling takes place. Missing or unreadable DMSO values reduce the denominator count and trigger a warning. The default minimum is three numeric vehicle readings and M must be positive. An incomplete map, invalid treatment assignment, insufficient numeric DMSO readings or a non-positive control mean stops the entire study. No report is produced.

For a numeric signal **x** in a non-excluded well, calculate the following values.

| Output | Calculation |
|---|---|
| `pct_dmso` | 100 × x / M |
| `reduction_pct` | 100 − pct_dmso, in percentage points relative to vehicle |
| `log2_ratio` | log₂(x / M) when the ratio is positive |
| `raw_robust_z` | (x − plate median) / (1.4826 × plate MAD) |
| `dmso_robust_z` | (x − DMSO median) / (1.4826 × DMSO MAD), after control eligibility |

MAD is the median absolute deviation from the median. Zero spread yields a blank robust score. Standard deviations are sample SDs with divisor n − 1, undefined for one observation. CV is 100 × SD / absolute mean, undefined at zero mean. A 50,000 RLU measurement on a plate with a DMSO mean of 40,000 is 125% DMSO and −25% reduction. Retaining values outside 0–100% helps identify genuine increases and denominator problems.

For a single named positive condition with the same dose, at least two numeric positive readings and a mean **P** lower than M, calculate **Z′ = 1 − 3(SD_DMSO + SD_positive) / (M − P)**. Mixed positive identities or doses, an inverted direction and incomplete controls leave Z′ blank. A control PROTAC series should normally use `control`. Variable control titrations are unsuitable as a single low reference. The [Assay Guidance Manual](https://www.ncbi.nlm.nih.gov/books/NBK83783/) covers control variability, separation and spatial checks.

## QC and positional effects

The following are editable software defaults for investigation. The lab should establish acceptance criteria on reference plates before using them to make screening decisions. Only denominator eligibility blocks the DMSO calculation. A flag never changes an input or deletes a well. `ready` means that none of the implemented checks requested review. It does not certify the assay.

| Test | Default and action |
|---|---|
| Coverage | Count missing, non-numeric, saturated and formula-containing wells separately from measured zeros. Report the valid and physical counts. |
| Dispersion | Flag absence of variation. Review DMSO CV above 20% and Z′ below 0.5 when defined. |
| Raw extremes | Flag absolute robust z ≥ 3.5. Independently flag signal below 10% of a positive plate median. This second rule can identify very low blocks on a heterogeneous plate. |
| Edge shift | 100 × (outer-ring median / interior median − 1). Flag absolute values above 20%. Leave blank without a usable interior median or numeric edge. |
| Spatial summaries | Use all measured wells, including labelled exclusions, for raw summaries by row, column, edge and contiguous half-row/half-column blocks. These regions have no implied treatment. |
| Reader settings | Compare each recorded setting to the supplied HiBiT reference and compare embedded settings within assay. Retain reader values. Missing fields or different textual conventions can produce a warning. |
| Missing assignments | Every physical well must be assigned. A missing measurement may be retained under a known assignment. |

Raw flag labels include `missing`, `overflow`, `formula`, `invalid`, `nonpositive`, `near_floor`, `low_raw` and `high_raw`. Several can apply at once. The count of flagged wells counts each position once. Known blanks and active positive controls may be expected to trigger these flags. A near-floor flag is relative to the plate distribution and does not establish the detector's physical limit.

When randomisation is unknown, the report warns that the study is assumed non-randomised. Confirmed non-randomised designs also receive a caution. Where each concentration occurs in exactly one quadrant, concentration and position are confounded. A row or edge pattern could arise from the intended layout. The software therefore shows it without attempting to correct it. A single DMSO column cannot by itself distinguish a whole-plate gradient from treatment response. Inspect the control scatter, the physical map and independent repeats.

## Comparing reads

For all pairs within assay and size, match non-excluded numeric raw readings on the physical well. For reads in the same assay and analysis group, separately compare available sample medians for identical compound and dose. Report overlap count, Pearson r, Spearman rank correlation with average ranks for ties, and the median of second minus first. Correlations need at least three pairs and variation on both axes. A high correlation can coexist with a systematic offset. Same-address comparisons may reflect layout, and are descriptive when the designs differ.

## Technical repeats and viability

Within each group, assay, role, compound and dose, pool all usable normalised wells in the same `unit` by the median. Average those medians across measured units without weighting by technical well count. Report planned and measured counts, min, max and between-unit sample SD. For instance, two technical wells at 10 and 30 give 20 for that unit. A second independent unit at 80 gives an overall mean of 50. One unit yields no estimate of between-unit spread. The experimental unit comes from explicit metadata or the provisional [n1/n2 rule](METADATA.md). The software cannot verify statistical independence.

For paired assays, normalise each plate to its own DMSO. Within each declared pair, match exact role, compound ID and numeric µM dose. Aggregate technical wells by median within that pair and retain matches and unmatched observations. A missing numeric partner gives `missing_partner`, and a paired viability median below the configurable 70% default gives `low_viability_signal`. Otherwise the match is `paired`. No declared link gives `unpaired`. A normalised viability signal of 70% does not necessarily equal 70% viable cells. Verify how the viability assay scales and whether higher values mean more viable cells. Inverse and already normalised assays need separate handling. No ratio of HiBiT to viability is computed.

## Dose profiles

The software reports the minimum measured mean signal, the first dose at which it occurs, and rebound in percentage points from the minimum to the last measured dose. It gives Spearman correlation against log₁₀ concentration for at least three doses. For at least two doses, integrate the observed mean percentage by the trapezoidal rule on the log₁₀ concentration axis and divide by the observed log-dose span. This measures average signal over the measured range. Compare areas only across comparable dose ranges. Missing interior doses are bridged between available neighbours. Inspect support counts at each concentration.

The optional estimate in `midpoint_um` is the **relative midpoint** of a descending four-parameter logistic model. For positive concentration d, the predicted percentage is

```text
bottom + (top − bottom) / (1 + (d / midpoint)^hill)
```

PlateLume uses bounded, unweighted least squares on dose means. It fits log₁₀ midpoint between the smallest and largest tested log dose. Bottom is bounded at −50 to 200%, top at 0 to 300%, and Hill slope at 0.1 to 6. Initial bottom is the larger of zero and the minimum, initial top is the smaller of 250 and the maximum, initial log midpoint is the median log dose, and initial slope is one. The Python SciPy fit allows up to 5,000 function evaluations. The browser uses a bounded damped least-squares method with an analytic Jacobian and up to 300 iterations. Numerically marginal fits may differ. Use one engine consistently for a study and check uncertain cases in Python. Fit SE is a first-order transformation of the covariance estimate for log midpoint. It measures model uncertainty conditional on these dose means.

| Status | Interpretation |
|---|---|
| `fewer_than_six_doses` | Fewer than six distinct positive measured concentrations. This includes the three-dose screen and a four-dose control series. |
| `small_or_non_decreasing` | First minus last response is below 20 percentage points. |
| `rebound` | Last response is at least 15 points above the observed minimum, after the preceding checks. |
| `fit_failed` | Optimisation failed or covariance estimation raised a warning. |
| `weak_or_unbracketed` | Require a finite covariance estimate, log-midpoint SE ≤ 0.5, R² ≥ 0.9, no parameter close to a bound, two doses strictly on each side, fitted span ≥ 20 points and a fitted half-response inside the measured response range. |
| `exploratory` | All checks passed. Review the raw curve, viability, unit counts, plate flags and plateaux before interpretation. |

The limits are conservative engineering choices for this version, with no claim of universal validity. The fitted midpoint need not correspond to 50% of vehicle. It is not automatically a DC50, an absolute IC50 or evidence of target-specific degradation. A high-dose rebound alone cannot identify its cause. The tool does not fit a hook-effect model. See [Assay Operations for SAR Support](https://www.ncbi.nlm.nih.gov/books/NBK91994/).

## PCA

Within each group and assay, construct a matrix with sample compounds as rows and the union of measured or mapped sample doses as columns. Each entry is a mean across available unit medians, expressed as % DMSO. Exclude incomplete profiles and list them in `pca_audit.tsv`. No imputation takes place. Columns with a range ≤ 10⁻¹⁰ percentage points are omitted. Centre each remaining column and divide by its sample SD. The first two right singular vectors supply the loadings and matrix projection supplies the scores. Each component sign is oriented so its largest absolute loading is positive. Variance percentages use all squared singular values.

The software requires three complete compounds, two variable columns and numerical rank of at least two. Python uses NumPy SVD. The browser uses a one-sided Jacobi SVD and defers PCA with more than 128 variable concentrations to Python. One raw signal per well is insufficient. If different series use incompatible concentration panels, give them distinct groups. Scores can reflect viability or position. PCA is descriptive and does not assign a mechanism, establish significance or estimate reproducibility.
