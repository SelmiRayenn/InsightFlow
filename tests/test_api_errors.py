import psycopg
from fastapi.testclient import TestClient
from backend import account_models
from backend.supabase_accounts import app


def test_missing_tables_return_readable_json(monkeypatch):
    def unavailable():
        raise psycopg.errors.UndefinedTable('private database diagnostic')
    monkeypatch.setattr(account_models, 'connect', unavailable)
    with TestClient(app) as client:
        response = client.get('/api/me')
    assert response.status_code == 503
    assert 'setup_workbench.py' in response.json()['detail']
    assert 'private database diagnostic' not in response.text
