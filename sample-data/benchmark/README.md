# InsightFlow cleaning experiments

## Try three of the 40 examples

Open a project in InsightFlow, upload demo/iris-missing.csv and open the conversation. Expand **Experiment learning** and enable it before sending **Prepare this dataset**. Review the proposed fills. Repeat for the other two uploads in the same project and account. The experiment counts once its comparison succeeds, even if you skip the changes. Approval is needed to save a cleaned version.

| File | Column with hidden values | Missing / rows | Original v1 prediction | Validation winner |
| --- | --- | ---: | --- | --- |
| iris-missing.csv | sepal length (cm) | 22 / 149 | KNN | Random forest |
| penguins-missing.csv | body_mass_g | 51 / 342 | KNN | Random forest |
| tips-missing.csv | total_bill | 36 / 242 | Random forest | Random forest |

These examples use all other columns as predictors. Each file hides 15% of one column using Python random.Random(101). The matching file in sources/ contains the true values in identical row order. Use those originals only for checking the filled values. These three examples are drawn from the benchmark, so they demonstrate the workflow and cannot establish generalization.

The demo folder contains one CSV for every source. Look up the filename in demo-key.csv for the column, original value and line number (header = 1). Run `python -m meta_learning.examples` to regenerate these files. Keep the key separate from training and from uploads.

The 25 added datasets come from [Rdatasets](https://vincentarelbundock.github.io/Rdatasets/). Their source URLs are in manifest.json. The collection includes numeric teaching examples, economic time series, ecological measurements and survey data. These are sampled tables. Randomly masking time series does not evaluate future forecasting.

## What learns

The public Ridge regression estimates four relative errors. InsightFlow still compares mean, median, KNN and random forest on observed values. The lowest validation mean absolute error (MAE) determines the measured winner. The agent flags a runner-up within 5%. An actual missing value can have a different cause than a deliberately hidden value.

Experiment learning starts off. If enabled, successful eligible comparisons supply six features and four validation losses normalized by observed standard deviation. No raw cells enter the private training tables. The training set uses up to 500 recent distinct trials. The original CSV hash groups versions and identical reuploads. Reordering or modifying the original file may create a different group.

After three distinct originals, the worker holds out each group in turn and fits a regularized adjustment to the public predictions. It activates a private model only if average excess validation error decreases. This is an internal selection check with limited evidence at small sample sizes. Pause returns to public rankings. Forget removes this member's private trials and adjustment in this project. Personalization separately remembers choices. Neither option trains the language model.

## Reproduce from the repository or extracted archive

Use the project's Python environment. The offline experiment scripts need numpy, pandas, scikit-learn and httpx.

1. Run `python -m meta_learning.evaluate` to fit and evaluate from trials.csv. It writes candidate.json, evaluation.json, evaluation-by-source.csv and the selected root ranker.json.
2. To regenerate the trials first, run `python -m meta_learning.benchmark` using the included snapshots, then rerun evaluation. No download is needed. The optional --collect refresh depends on network access and local copies of the three original UCI datasets. Skip it for reproducibility.

manifest.json lists original URLs, snapshot columns, sizes and SHA-256 checksums. These are sampled numeric subsets, up to 450 complete rows and 11 columns, with constants and duplicate records filtered during collection. Check upstream terms before redistribution.

## Interpreting trials.csv

Each row represents one of 1,392 comparisons across 40 sources. Up to five columns per source were tested with seeds 17 and 37, hiding approximately 10% or 25% of values uniformly or with greater probability for higher values of the first predictor. This covers neither every missingness mechanism nor categorical imputation.

- source, column, mechanism and seed identify the experiment.
- missing, skew, kurt, correlation, distinct and width describe the incomplete column and predictors. Skew, kurtosis and maximum correlation are absolute values.
- mean, median, knn and random_forest are the four training targets, each a normalized validation MAE. Lower is better.
- test_* measures each method on the inner evaluation split. masked_mae checks the measured winner against the original hidden cells. These fields are excluded from fitting.

## Evaluation

Each fold excludes one full source from training. Each source receives equal weight. The three sources seen by the original baseline are excluded from the deployment comparison. Agreement includes tied validation winners. Excess error is the selected method's validation MAE minus the lowest validation MAE, divided by the observed standard deviation. Lower is better for both error measures.

| Across 37 sources | Original | Expanded |
| --- | ---: | ---: |
| First choice matches a validation winner | 56.91% | 68.10% |
| Mean excess validation error | 0.02370 | 0.01536 |
| Normalized evaluation MAE of first choice | 0.41644 | 0.40673 |

The expanded ranker passed both error checks and is active as public-v2. Evaluation MAE participates in the deployment decision. A separate untouched corpus would be needed for final performance claims.

### Effect of adding 25 sources

This comparison uses only the 920 newly generated trials. The previous 15-source candidate was frozen before expansion. The expanded model is refitted without each evaluated source.

| Model | Agreement | Excess error | Evaluation MAE |
| --- | ---: | ---: | ---: |
| Original public v1 | 59.48% | 0.02487 | 0.39779 |
| Previous 15-source candidate | 69.32% | 0.01595 | 0.38930 |
| Expanded candidate | 70.02% | 0.01559 | 0.38949 |
