# Vue data-science workspace

This version lives in InsightFlow-work. Vue is under frontend; FastAPI, PostgreSQL access, and processing are at the project root.

## Features

The workspace opens in Conversation. Attach or select a CSV, describe a change, and use the response buttons to preview it, edit its settings, or open a detailed tool. Approval saves a new version. The assistant receives up to 12 recent turns for follow-up questions. Chat is stored per user and version in PostgreSQL. The last 30 exchanges are displayed; datasets, recipes, reviews and experiments remain stored in PostgreSQL.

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

## Start on Windows

Use Python 3.13, Node.js and PostgreSQL 17. From the repository root run:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe start_app.py --local
```

Visit http://127.0.0.1:8018/ and create a separate local account. The launcher starts a worker and a private PostgreSQL cluster under %LOCALAPPDATA%\InsightFlow\local-v1 on loopback port 55441. PostgreSQL remains available after the web server exits. The local service uses Argon2 passwords and eight-hour sessions. Local email addresses are unverified. Use synthetic identities and datasets for demonstrations. Local accounts, projects and files do not sync with Supabase. Cloud email verification and security settings require hosted mode.

Try [the sample walkthrough](../sample-data/README.md). Suggested inputs use column names, cardinality and missingness. Review them for future outcomes and other data leakage before training.

## Model and hosted services

For optional local chat on Windows x64, run `.venv\Scripts\python.exe install_local_model.py`. It downloads a pinned llama.cpp CPU server and Qwen2.5-1.5B-Instruct Q4_K_M (about 1.15 GB total). Re-run to resume an interrupted download. Files are verified by SHA-256 and kept under .private/llm. The launcher detects the installed model and starts its authenticated loopback API on port 18084. Chat uses limited conversation context and measured summaries. Verify generated interpretations against the tables. Without a model, a local data guide can still explain statistics and experiment scores.

For Supabase, follow [account setup](accounts.md), apply database/projects.sql and run `.venv\Scripts\python.exe setup_workbench.py`. Start with `.venv\Scripts\python.exe start_app.py` without --local. Hosted mode reads DATABASE_URL, SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY from .env. Configure LLM_API_URL (complete OpenAI-compatible chat completions URL), LLM_API_KEY and LLM_MODEL for remote chat. Set $env:INSIGHTFLOW_REMOTE_ONLY='1' in PowerShell before launch to prefer the configured remote provider over an installed model. A remote request includes recent chat, column summaries, correlations and experiment metrics. Never put credentials into chat. Invitation email needs a public HTTPS APP_PUBLIC_URL and either SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD and SMTP_FROM or MAILTRAP_TOKEN and MAILTRAP_FROM_EMAIL. Supabase verification emails are configured separately.

## Files

| File | Purpose |
|---|---|
| frontend/components/Workspace.vue | Dataset selection, tools, approval, results, reviews, exports and chat |
| frontend/components/workbench.css | Responsive styling matching the current dark/light theme |
| data_science/engine.py | CSV validation, profiling, transformation, EDA and ML experiments |
| backend/workbench.py | Project-scoped API routes and PDF generation |
| backend/worker.py | Persistent background job processing |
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
cd frontend
npm.cmd run build
```

The test database must be separate from the real Supabase project because tests create and remove synthetic auth records.
