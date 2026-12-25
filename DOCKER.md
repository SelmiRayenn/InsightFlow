# InsightFlow on Docker Desktop

Run these PowerShell commands from InsightFlow-work with Docker Desktop in Linux container mode.

    .\docker-setup.ps1
    docker compose up -d --build
    docker compose ps

Open http://127.0.0.1:8019 and sign in. The original Windows server uses 8018.
These are separate copies. Choose one for ongoing edits. Signing in again is expected.
The Docker app uses local accounts, not hosted Supabase. It stays on this computer.
An invitation email does not expose this local server to another computer.

## Services

- api serves the Vue production build and FastAPI. Only this service publishes a port, on loopback.
- worker processes queued experiments and cleaning plans.
- model runs llama.cpp with .private/llm/model.gguf mounted read-only.
- db stores PostgreSQL data in insightflow_pgdata. init applies SQL on startup and exits.
- The setup script generates missing database and model credentials once in the ignored .env file.
  Keep this file private and retain it across restarts. SMTP configuration goes only to the API.
  Changing SMTP settings requires docker compose up -d --force-recreate api.
  Do not replace the database password after the volume has been initialized without rotating it in PostgreSQL.

## Import only on a fresh installation

Skip this if you already have projects in Docker. Run the Windows app first and pause edits.
Before starting the Docker API and worker, initialize the empty database and run the optional copy.

    .\docker-setup.ps1
    docker compose up -d db
    docker compose run --rm init
    .\.venv\Scripts\python.exe docker_import.py

The import requires PostgreSQL 17 client tools on Windows. It copies accounts, password hashes,
memberships, pending invitations, projects and data, skipping login sessions and account security
requests. It refuses to import into an existing account database. No ongoing synchronization occurs.

## Routine commands

    docker compose logs --tail 40 api worker model
    docker compose stop
    docker compose start db model api worker
    docker compose up -d --build

Use the last command after code changes. Keep the named volume when removing containers.
Do not use the volume-removal option unless you intend to erase the Docker database.
