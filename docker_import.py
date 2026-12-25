"""One-time Windows local workspace import. Requires an empty Compose database."""
import os
import subprocess
from pathlib import Path
import psycopg

root = Path(__file__).resolve().parent
target = ['docker','compose','exec','-T','db','psql','-X','-U','insightflow','-d','insightflow','-v','ON_ERROR_STOP=1']
def query(sql):
    return subprocess.check_output(target+['-Atc',sql],cwd=root).strip().decode()

if __name__ == '__main__':
    if query('select count(*) from auth.users') != '0':
        raise SystemExit('Docker already contains accounts. Import cancelled.')
    password = (Path(os.environ['LOCALAPPDATA'])/'InsightFlow/local-v1/db-password').read_text().strip()
    pg_dump = Path(os.environ['ProgramFiles'])/'PostgreSQL/17/bin/pg_dump.exe'
    with psycopg.connect(host='127.0.0.1',port=55441,user='insightflow',password=password,dbname='postgres') as source:
        source.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        snapshot = source.execute('SELECT pg_export_snapshot()').fetchone()[0]
        counts = 'SELECT (SELECT count(*) FROM auth.users),(SELECT count(*) FROM insightflow.projects),(SELECT count(*) FROM insightflow.datasets),(SELECT count(*) FROM insightflow.turns)'
        expected = source.execute(counts).fetchone()
        data = subprocess.check_output([pg_dump,'-h','127.0.0.1','-p','55441','-U','insightflow',
            '-d','postgres','--snapshot='+snapshot,'-a','-n','auth','-n','insightflow',
            '--exclude-table-data=insightflow.auth_sessions','--exclude-table-data=insightflow.auth_requests',
            '--encoding=UTF8'], env={**os.environ,'PGPASSWORD':password})
    # PostgreSQL 17 exports a setting absent from the PostgreSQL 16 destination.
    data=data.replace(b'SET transaction_timeout = 0;',b'',1)
    result=subprocess.run(target+['-1'],input=data,cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    if result.returncode:
        raise SystemExit(next((line[:140] for line in result.stderr.decode(errors='replace').splitlines() if 'ERROR' in line or 'invalid command' in line),'Import failed'))
    if query(counts)!='|'.join(map(str,expected)):
        raise SystemExit('Counts differ. Check the Docker database before use.')
    print('Verified counts for users, projects, datasets, conversation turns:',expected)
