# InsightFlow

A conversation-first workspace for cleaning and evaluating tabular data. Ask a question to inspect a dataset or request a plan to change it. Review the proposed operations before saving a new version.

## Run on Windows

Use Python 3.13, Node.js and PostgreSQL 17. In PowerShell from this directory:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe start_app.py --local
```

Open http://127.0.0.1:8018/. Local accounts are separate from Supabase. On a fresh installation, run `python install_local_model.py` with the virtual environment active for optional local Qwen chat. Hosted installations must apply the updated database/workbench.sql before starting the server. See [configuration and limits](docs/FULL_WORKSPACE.md).

## Try the workflow

Upload [experiment.csv](sample-data/experiment.csv). Send "Prepare this dataset and predict renewed". Review the missing values, compare the errors and approve selected steps. A new version preserves the original. Asking "How should I clean this dataset?" only requests advice.

## Architecture

| Folder | Responsibility |
| --- | --- |
| frontend | Vue application, one composer, review and memory controls |
| backend | FastAPI, project permissions, accounts, approvals, reports and worker |
| agent | Intent routing, LangGraph orchestration, constraints and online preference estimation |
| mcp_servers | In-process MCP client and separate science and public dataset servers |
| data_science | CSV validation, statistics, experiments, classification and transformations |
| meta_learning | Offline ranking model trained on public experiments |
| llm | Structured goal interpretation |
| database | PostgreSQL schemas for project data, chat, preferences and jobs |

## Personalization

Choose **Personalization** in Conversation to pause learning, forget all preferences in this project or clear the chat for this version. Learning is enabled initially. The behavior model uses counts of confirmed decisions grouped by member, project, column name and operation family. It never uses another member's decisions or sends the preference table to an LLM.

Choosing median twice for a column can preselect median during the next similar review. A smoothed majority must reach 67% with at least two observations. Choosing the experimental winner records a preference for the current experiment winner, irrespective of which algorithm wins. Dismissing a completed review counts as skipping its steps. Canceling unfinished work does not count. An explicit mean or median instruction overrides the learned default. Scores are independent of preferences.

Preferences influence new proposals only. Resetting them leaves saved datasets, plans, conversations and audit records intact. A matching column name in a different CSV in the same project can have a different meaning, so always inspect the preview. The planner supports a bounded set of operations. Read [the agent guide](docs/AGENT.md) for examples and evaluation limits.
