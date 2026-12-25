"""Opt-in localhost workspace. Never reads the hosted configuration."""
import os
import secrets
import subprocess
import shutil
from pathlib import Path
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from backend.account_models import Credentials, Signup, connect, database
from backend.projects import ensure_personal_project, project_router
from backend.workbench import workbench_router
from backend.supabase_accounts import digest, protect_writes, invalid_input, RequestValidationError

ROOT = Path(__file__).resolve().parents[1]
STORE = Path(os.getenv('LOCALAPPDATA', Path.home())) / 'InsightFlow' / 'local-v1'
app = FastAPI(title='InsightFlow local')
app.middleware('http')(protect_writes)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost','127.0.0.1'])
app.add_exception_handler(RequestValidationError, invalid_input)
hasher = PasswordHasher()
SESSION_COOKIE = 'if_docker' if os.getenv('INSIGHTFLOW_CONTAINER') == '1' else 'if_local'


def prepare():
    STORE.mkdir(parents=True, exist_ok=True)
    binary = Path(shutil.which('pg_ctl') or 'C:/Program Files/PostgreSQL/17/bin/pg_ctl.exe')
    cluster = STORE / 'postgres'
    password = STORE / 'db-password'
    if not (cluster / 'PG_VERSION').exists():
        password.write_text(secrets.token_hex(32), encoding='ascii')
        subprocess.run([binary.with_name('initdb.exe'), '-D', cluster, '-U', 'insightflow',
                        '--auth=scram-sha-256', '--encoding=UTF8', '--locale=C', '--pwfile', password], check=True)
    if subprocess.run([binary,'-D',cluster,'status'],stdout=subprocess.DEVNULL).returncode:
        subprocess.run([binary,'-D',cluster,'-l',STORE/'pg.log','-o','-p 55441 -h 127.0.0.1','start'],check=True)
    os.environ['DATABASE_URL'] = f"postgresql://insightflow:{password.read_text()}@127.0.0.1:55441/postgres"
    os.environ['INSIGHTFLOW_LOCAL_DB'] = '1'
    for key in ('LLM_API_KEY','SMTP_PASSWORD','MAILTRAP_TOKEN'):
        os.environ.pop(key,None)
    with connect() as db:
        db.execute('CREATE SCHEMA IF NOT EXISTS auth; CREATE TABLE IF NOT EXISTS auth.users(id uuid PRIMARY KEY, secret text NOT NULL)')
        for sql in ['supabase_auth.sql','projects.sql','workbench.sql']:
            db.execute((ROOT/'database'/sql).read_text(encoding='utf8'))


def local_user(if_local: str = Cookie(default='', alias=SESSION_COOKIE), db=Depends(database)):
    row = db.execute("""SELECT p.id,p.email,p.role FROM insightflow.auth_sessions s
        JOIN insightflow.auth_profiles p ON p.id=s.profile_id
        WHERE token_hash=%s AND expires_at>now()""",(digest(if_local),)).fetchone()
    if not row:
        raise HTTPException(401,'Sign in to continue')
    return {**row,'id':str(row['id']),'local':True}


@app.get('/api/runtime')
def runtime():
    return {'local':True}


@app.get('/api/me')
def me(user=Depends(local_user)):
    return user


@app.post('/api/accounts')
def register(data: Signup, db=Depends(database)):
    uid = str(uuid4())
    db.execute('INSERT INTO auth.users VALUES (%s,%s)',(uid,hasher.hash(data.password)))
    if not db.execute('INSERT INTO insightflow.auth_profiles(id,email) VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING id',
                      (uid,data.email.lower())).fetchone():
        raise HTTPException(409,'This local account already exists.')
    ensure_personal_project(db,uid)
    return {'local':True}


@app.post('/api/session')
def login(data: Credentials,response: Response,db=Depends(database)):
    row = db.execute('SELECT id,secret FROM auth.users JOIN insightflow.auth_profiles USING(id) WHERE email=%s',
                     (data.email.lower(),)).fetchone()
    try:
        if not row or not hasher.verify(row['secret'],data.password):
            raise HTTPException(401,'Incorrect email or password.')
    except VerifyMismatchError:
        raise HTTPException(401,'Incorrect email or password.') from None
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO insightflow.auth_sessions VALUES (%s,%s,now()+interval '8 hours')",(digest(token),row['id']))
    response.set_cookie(SESSION_COOKIE,token,httponly=True,samesite='strict',max_age=28800)
    return {'local':True}


@app.delete('/api/session')
def logout(response: Response,if_local: str = Cookie(default='', alias=SESSION_COOKIE),db=Depends(database)):
    db.execute('DELETE FROM insightflow.auth_sessions WHERE token_hash=%s',(digest(if_local),))
    response.delete_cookie(SESSION_COOKIE)
    return {'signed_out':True}


app.include_router(project_router(local_user))
app.include_router(workbench_router(local_user))
app.mount('/',StaticFiles(directory=ROOT/'frontend'/'dist',html=True))
