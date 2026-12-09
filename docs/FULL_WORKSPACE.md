# Vue data-science workspace

This version lives in InsightFlow-work. Vue is under web; FastAPI, PostgreSQL access, and processing are at the project root.

## Features

The workspace opens in Conversation. Attach or select a CSV, describe a change, and use the response buttons to preview it, edit its settings, or open a detailed tool. Approval saves a new version. The assistant receives up to 12 recent turns for follow-up questions. Conversation text stays in component memory for the current browser session and is reset on a full refresh; datasets, recipes, reviews and experiments remain stored in PostgreSQL.

- Existing Supabase registration, verification, login, account security settings and project membership remain the entry points.
- Upload UTF-8 comma-separated CSVs and preserve originals in private project storage in PostgreSQL.
- Inspect dimensions, missing values, exact repetitions, numeric summaries, skewness, and possible outliers using the 1.5 IQR rule. Potential outliers are flags for investigation.
- Preview trimming, duplicate removal, mean/median/mode filling, and dropping rows with empty selected values. Approval writes an immutable child version.
- Compare mean, median, nearest-neighbor regression and random forest for numeric filling. Validation chooses the method and a separate holdout measures errors. Approval saves a child version.
- Explore numeric histograms, categorical counts, Pearson correlations and paginated text filters.
- Train a majority baseline, logistic regression, decision tree and random forest classifier under the same grouped split. Results retain configurations, accuracy, macro F1 and confusion matrices.
- Read older versions to undo a transformation and create new branches from them.
- Comment on a version; reviewers, moderators and owners can approve or reject it.
- Export a PDF including profile, recipe, experiment scores and review history. Inspect project audit events.
- Ask the contextual assistant. With a configured LLM provider, it receives the question and measured summaries. Otherwise a local guide explains available facts and workflows. It cannot execute arbitrary code or mutate datasets.

## Start locally

From InsightFlow-work in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_workbench.py
cd web
npm.cmd install
npm.cmd run build
cd ..
.\.venv\Scripts\python.exe start_app.py
```

In another terminal from InsightFlow-work:

```powershell
.\.venv\Scripts\python.exe data_worker.py
```

Open http://127.0.0.1:8018/. For Vite development, run `npm.cmd run dev` from web; its API proxy targets 8018. Queue state is persisted in PostgreSQL, so starting the worker processes queued jobs. Worker claims use row locks with SKIP LOCKED. Failed jobs expose an error; stale running jobs become failed after 15 minutes when a worker checks them.

The existing .env supplies DATABASE_URL, SUPABASE_URL, and SUPABASE_PUBLISHABLE_KEY. Keep it private. `setup_workbench.py` creates additive tables in the existing insightflow schema. Existing auth/project tables must already be installed. RLS and PUBLIC revocation protect these tables from direct unauthenticated API access. FastAPI checks project membership on every route through the server database connection.

## Service setup still required on this machine

The Supabase connection recovered and the workbench tables were installed on 6 December 2026. The Vue server and experiment worker were restarted after setup. Automated integration tests use a separate local PostgreSQL database with synthetic identities. They do not establish email delivery.

SMTP host and user exist locally, but SMTP_PASSWORD is absent. Invitation emails require a complete mail-provider configuration. In-app invitations retain their existing workflow. LLM settings are present; live provider availability and billing were not exercised in the automated tests.

## Files

| File | Purpose |
|---|---|
| web/components/Workspace.vue | Dataset selection, tools, approval, results, reviews, exports and chat |
| web/components/workbench.css | Responsive styling matching the current dark/light theme |
| data_engine.py | CSV validation, profiling, transformation, EDA and ML experiments |
| workbench.py | Project-scoped API routes and PDF generation |
| data_worker.py | Persistent background job processing |
| database/workbench.sql | Dataset, experiment, review and audit tables |
| setup_workbench.py | Additive database setup |
| tests/test_workbench.py | End-to-end API tests with isolated PostgreSQL |

## Operating limits and evaluation

Files are limited to 1 MB, 5,000 rows and 50 columns. Experiments select 1–10 predictors. Only empty strings and whitespace are treated as missing. Identifiers and numeric category codes require the user's judgment when selecting targets and predictors. No domain-specific rounding or range clipping is applied to estimates.

Numeric cleaning uses a single approximately 60/20/20 grouped split of known target rows with fixed seeds. Duplicated records stay together. Numeric predictor gaps are filled inside each training pipeline; categorical inputs are one-hot encoded. Scores apply to held-out known values. Nonrandom missingness, longitudinal records and entity correlations need domain-specific evaluation.

Classification is limited to 2–20 classes, each with at least five distinct predictor records. It uses one split from stratified group cross-validation, preserving identical selected inputs in a partition. It compares algorithms with fixed settings; it is not a hyperparameter search. Repeated tuning based on these results needs another untouched final evaluation.

Persisted results include predictions and parameters; standalone downloadable fitted classifier artifacts are outside the implemented UI. Datasets are stored as text in PostgreSQL for the bounded local project; larger production datasets would require object storage and quotas. This is a functional academic implementation within the stated limits.

## Verification

Set INSIGHTFLOW_TEST_DATABASE_URL to a disposable PostgreSQL database and run:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --test tests/*.test.mjs
cd web
npm.cmd run build
```

The test database must be separate from the real Supabase project because tests create and remove synthetic auth records.
