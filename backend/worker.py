"""Run with the Vue API to process persisted cleaning and classification jobs."""
import argparse
import os
import logging
import time
import psycopg

from psycopg.types.json import Jsonb
from backend.account_models import connect
from data_science.engine import cleaning_experiment, classify
from start_app import load_settings


def process_one():
    with connect() as db:
        db.execute("UPDATE insightflow.experiments SET status='failed',error='Worker timed out. Start a new experiment.' WHERE status='running' AND started_at<now()-interval '15 minutes'")
        job = db.execute("SELECT * FROM insightflow.experiments WHERE status='queued' ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1").fetchone()
        if not job:
            return False
        db.execute("UPDATE insightflow.experiments SET status='running',started_at=now() WHERE id=%s", (job['id'],))
        source = db.execute('SELECT csv_text FROM insightflow.datasets WHERE id=%s', (job['dataset_id'],)).fetchone()
    try:
        operation = cleaning_experiment if job['kind'] == 'cleaning' else classify
        result = operation(source['csv_text'], job['config'])
        with connect() as db:
            db.execute("UPDATE insightflow.experiments SET status='ready',result=%s WHERE id=%s AND status='running'", (Jsonb(result), job['id']))
    except Exception as exc:
        logging.exception('Experiment %s failed', job['id'])
        message = str(exc) if isinstance(exc, ValueError) else 'Experiment failed. Try different columns or a smaller dataset.'
        with connect() as db:
            db.execute("UPDATE insightflow.experiments SET status='failed',error=%s WHERE id=%s", (message, job['id']))
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--once', action='store_true')
    options = parser.parse_args()
    if os.getenv('INSIGHTFLOW_LOCAL_DB') != '1':
        load_settings()
    while True:
        try:
            if not options.once:
                from agent.orchestrator import process_plan
                process_plan()
            process_one()
        except psycopg.Error:
            logging.error('Database unavailable. Retrying in five seconds.')
            if options.once:
                raise
            time.sleep(5)
        if options.once:
            break
        time.sleep(1)
