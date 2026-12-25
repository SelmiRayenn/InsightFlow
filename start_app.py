"""Start the local app using the private DATABASE_URL saved in .env."""
import os
import subprocess
import sys
import secrets
import threading
from pathlib import Path
import uvicorn

def load_settings(mail_only=False):
    settings = Path(__file__).with_name(".env")
    if settings.exists():
        for line in settings.read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            if mail_only and key.strip() not in {"SMTP_HOST","SMTP_PORT","SMTP_USER","SMTP_PASSWORD","SMTP_FROM"}:
                continue
            if separator and key.strip() in {"DATABASE_URL", "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM", "MAILTRAP_TOKEN", "MAILTRAP_FROM_EMAIL", "MAILTRAP_FROM_NAME", "APP_PUBLIC_URL", "LLM_API_URL", "LLM_API_KEY", "LLM_MODEL"}:
                os.environ[key.strip()] = value.strip().strip("\"").strip("'")
    if not mail_only and not os.environ.get("DATABASE_URL"):
        raise SystemExit("Set DATABASE_URL in .env before starting the app.")

if __name__ == "__main__":
    local = '--local' in sys.argv
    if local:
        from backend.local_workspace import prepare
        prepare()
    else:
        load_settings()
    os.environ["INSIGHTFLOW_LOCAL_HTTP"] = "1"
    root = Path(__file__).resolve().parent
    directory = root / '.private' / 'llm'
    server = directory / 'runtime' / 'llama-server.exe'
    weights = directory / 'model.gguf'
    children = []
    shutdown = threading.Event()
    token = secrets.token_urlsafe(32)
    if server.is_file() and weights.is_file() and os.getenv('INSIGHTFLOW_REMOTE_ONLY') != '1':
        os.environ['INSIGHTFLOW_LOCAL_TOKEN'] = token

    def local_model():
        if os.getenv('INSIGHTFLOW_REMOTE_ONLY') == '1':
            return
        while not (server.is_file() and weights.is_file()):
            if shutdown.wait(5):
                return
        process = subprocess.Popen([str(server), '-m', str(weights), '--host', '127.0.0.1',
            '--port', '18084', '-c', '4096', '-np', '1', '--alias', 'insightflow',
            '--api-key', token, '--no-webui'], stdout=subprocess.DEVNULL)
        children.append(process)
        os.environ['INSIGHTFLOW_LOCAL_TOKEN'] = token

    watcher = threading.Thread(target=local_model, daemon=True)
    watcher.start()
    try:
        children.append(subprocess.Popen([sys.executable, '-m', 'backend.worker']))
        if local:
            load_settings(mail_only=True)
        uvicorn.run("backend.local_workspace:app" if local else "accounts:app", host="127.0.0.1", port=8018)
    finally:
        shutdown.set()
        watcher.join()
        for child in children:
            child.terminate()
            child.wait()
