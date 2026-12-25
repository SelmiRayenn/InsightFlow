# InsightFlow domain annotation pilot

Start with sample-data/domains/annotations.csv. Filter by source and research_objective. Each row describes one column for one proposed research question. There are 100 datasets, 36 broad domain labels, 71,624 records, 613 distinct source-column pairs and 1,226 ratings across 200 questions. These are provisional, assistant-authored judgments. No expert has approved them.

## Example

In carseats, Income is essential (5) when comparing sales by income level. It is secondary (2) when comparing sales by advertising expenditure. Both questions keep Sales as the outcome. An optional field may remain in the analysis. A low score never instructs the app to delete a column.

## What the ratings mean

| Score | Interpretation | Recommended handling |
| --- | --- | --- |
| 5 | Outcome or main comparison variable | Preserve. Do not use the outcome as its own predictor. Review fills for the comparison variable. |
| 4 | Supporting context | Review relevance, timing, confounding and leakage. |
| 3 | Grouping key or fixed reference | Preserve grouping or interpretation, exclude from automatic predictors. |
| 2 | Secondary to this question | Keep available for future questions. |
| 1 | Restricted for this objective | A potential proxy or later observation. Exclude pending review. |

The rubric prioritizes the role in the question. A domain such as economics carries no intrinsic priority. must_keep protects the field, while allow_imputation and allow_as_predictor address separate decisions. A yes marks analytical relevance only. Check data access, sensitive attributes, timing and study design separately. Questions are descriptive. No causal effects are asserted.

## Data and provenance

- sample-data/domains/manifest.json lists the file path, upstream source, documentation, domain, row count, columns and SHA-256 for each table. Check upstream terms before redistributing.
- sample-data/benchmark/sources/ holds the original 40 numeric snapshots. sample-data/domains/sources/ holds 60 additional [Rdatasets](https://vincentarelbundock.github.io/Rdatasets/) tables projected to columns for the two questions and selected grouping keys. These are subsets of upstream columns. Missing cells and repeated observations are retained. The row count is not a count of independent people or cases.
- observed_type is based on observed values. Numeric codes can represent categories. missing_cells counts empty cells, NA and NaN. strongest_absolute_r and paired_column use complete, nonconstant numeric columns only. Blank means unavailable. Correlation does not determine importance.
- imputation_trials counts measured trials for a column in the existing 40-source benchmark. Do not sum repeated counts across questions. The additional 60 sources have no measured cleaning trials. Their ratings are separate from model targets.

## Review and reproduce

Use a separate working copy to review ratings. Check the question, original documentation, group structure, possible proxies, the focal variable and supporting fields. Record reviewer identity and status only after review. Retain disagreements. In particular, the generated questions intentionally identify a main pair of fields. Real questions may require more or fewer protected variables.

The objectives.psv file specifies two questions per source. Each ordered field list starts with the outcome and main comparison field followed by supporting fields. Spaces in column names are encoded with underscores. The script resolves exact column names first. Run python -m meta_learning.domains from the repository or extracted archive with Python 3.11+ to regenerate provisional ratings and package from included CSVs. It overwrites the generated annotations, so keep reviewed copies separate.

For future experiments split by entire source, keeping both questions and all columns of a table together. Do not feed the rating, field order, role, rationale, flags, question ID, source ID or reviewed fields into an importance predictor. Compare against independently reviewed labels and real questions before operational use. The current app does not apply these ratings automatically.
