# Cleaning test data

For a complete run, upload `experiment.csv` (180 synthetic customers, 20 missing spending amounts).
In Clean, select `spend` and use `visits` and `months` as predictors. Exclude `renewed` because it is a later outcome.
Compare all four methods, inspect the proposed values and approve a new version.
In Models, target `renewed` with `visits` and `months`. Avoid `customer_id` and any values fitted on the full dataset.
Compare macro F1 against the majority baseline, then open Review and export the PDF.

Upload `customer_data_messy.csv` in the InsightFlow workspace to test the cleaning prototype.

Expected suggestions include:

- one duplicate row;
- missing `email`, `age`, `city`, and `monthly_spend` values;
- leading or trailing whitespace in `full_name` and `city`.

Try these prompts after uploading it:

- `Remove duplicate rows and clean text spacing.`
- `What missing values should I handle first?`
- `Create a safe cleaning plan for this dataset.`
