"""Apply the additive workbench schema using the existing private connection."""
from pathlib import Path
from backend.account_models import connect
from start_app import load_settings

if __name__ == '__main__':
    load_settings()
    with connect() as db:
        db.execute((Path(__file__).parent / 'database' / 'workbench.sql').read_text())
    print('Dataset, experiment, review and audit tables are ready.')
