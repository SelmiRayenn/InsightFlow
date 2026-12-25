# InsightFlow agent

Install requirements.txt, rebuild web and restart start_app.py --local as described in FULL_WORKSPACE.md. Hosted installations must run setup_workbench.py to add the agent_runs table before restarting the worker. The data worker now runs both types of job.

## Reproduce the demo

1. Upload sample-data/experiment.csv. In Conversation, send “Prepare this dataset and predict renewed”. Use Send for both questions and requests.
2. The worker profiles the authorized dataset, asks the configured model for target and column constraints, validates the names, and builds a plan. If the model is unavailable it uses rules. Check whether the proposed inputs would be available at prediction time.
3. Expand the comparison. The predicted order is a research estimate. The chosen method minimizes validation mean absolute error (MAE). The test MAE is a separate check. Only the original recommendation has a value preview. You can choose a baseline or skip a step. Duplicate removal defaults to Skip. Dismiss and rerun to change the goal.
4. Approval creates a child version if changes are selected and queues optional classification. Classification uses complete predictors from the original rather than predictors imputed across the full dataset. The original remains available. Approval is idempotent. An agent plan survives refresh on its source version. Chat history is private to the member and the selected dataset version.

## Implementation and limits

- agent/orchestrator.py runs a bounded LangGraph workflow. mcp_servers/ provides two FastMCP servers over in-process MCP sessions. They do not expose ports. The data science server only sees the selected CSV. The public catalog supports bundled Iris and Wine and a fixed UCI red wine URL. No arbitrary filesystem, SQL or code execution is exposed. Imports are explicitly initiated from the empty workspace.
- The worker stores progress, tool trace, proposed actions and experimental scores in PostgreSQL. The API enforces membership and actor ownership. An external LLM may receive the goal and column names. The ranking and comparison tools run locally. Approval, model training and reporting use the existing application services.
- At most five eligible numeric columns per plan receive four-way comparison. Remaining columns use simple baselines. Column roles and leakage detection are heuristic. Inspect exclusions before approval. The agent cannot infer every identifier, outcome, time dependency or meaningful repeated row. Duplicate counts describe the source, and actual removal happens after other selected operations.
- Run python -m meta_learning.ranker to rebuild ranker.json from sample-data/meta-training.csv. The optional argument is the path to the team's cleaning-research folder containing results/experiments.csv and data/*.csv. There are 375 scenarios (1,500 evaluations), over three public sources: concrete strength, wine quality and energy efficiency. Features are missing rate, absolute skew and kurtosis, strongest absolute numeric correlation, distinct ratio and predictor count. Apart from missing rate these were extracted from complete reference columns, unlike partially observed runtime data. The ridge model estimates normalized validation MAE per method. Leave-one-source-out top choice agreement was 53.6%. This is a small pilot with repeated scenarios. It does not establish generalization or speed gains. All four candidates still run.
- Local and hosted accounts use separate databases. No background retraining on private uploads is performed.
