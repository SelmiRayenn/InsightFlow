# InsightFlow

InsightFlow is a Vue and FastAPI data-science workspace with Supabase authentication and PostgreSQL persistence. It supports CSV versions, cleaning experiments, EDA, classifier comparison, version reviews, PDF reports and a contextual assistant. See [workspace setup and limits](docs/FULL_WORKSPACE.md) and [account setup](docs/accounts.md).

[Start locally on Windows](docs/FULL_WORKSPACE.md#start-on-windows) or use the Supabase configuration. The launcher starts the experiment worker automatically. Use [experiment.csv](sample-data/experiment.csv) for a complete cleaning and classification example.

## Workspace workflow

1. Import and validate a CSV dataset while preserving the original.
2. Profile missing values, duplicates, column types, and basic statistics.
3. Preview a cleaning operation, confirm it, and save a new dataset version.
4. Explore distributions and relationships with charts and filters.
5. Train and compare baseline classification models using consistent metrics.
6. Add comments, review decisions, and export a report.

The workspace preserves each source version and saves approved transformations as new versions. Background experiments are handled by `data_worker.py`. The older cleaning prototype endpoints remain available to existing callers.

The assistant uses a configured LLM provider for conversational explanations and falls back to a local measured-data guide when the provider is unavailable.

## Team

- Rayen Selmi: data processing, AI and machine learning; Scrum Master.
- Aziz Labidi: backend, database, authentication and access control.
- Koussai Khelifi: frontend, user experience and charts.
- Shared responsibility: testing, integration, documentation and code review.

## Sprint 1: authentication and profiles

The initial Jira backlog contains five stories (16 Fibonacci story points): account registration, login, logout, profile editing, and role-based permissions. See the [Sprint 1 backlog](https://selmirayen369963.atlassian.net/jira/software/projects/IF/boards/3/backlog). Story points represent relative effort and uncertainty, not elapsed time. Sprint dates and duration should be reviewed with the team.

## Proposed technology

Vue 3 and Vite for the interface; FastAPI for the API; PostgreSQL for application metadata; Pandas, NumPy and scikit-learn for data processing and model evaluation. These are proposed choices and may change during design.

## Collaboration

Use Jira for stories and sprint tracking. Work in small branches, open pull requests for review, and link them to the relevant Jira story. Keep secrets and real datasets out of the repository.
