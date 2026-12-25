"""Project/member-local ridge updates trained only on normalized validation losses."""
import hashlib
import json
import numpy as np
from psycopg.types.json import Jsonb
from .ranker import ROOT, METHODS, features
from data_science.engine import parse, numeric


def public():
    model = json.loads((ROOT/'ranker.json').read_text())
    model['id'] = hashlib.sha256(json.dumps(model,sort_keys=True).encode()).hexdigest()[:16]
    return model


def vector(frame,target,inputs):
    selected = frame[[target,*inputs]]
    missing = float(frame[target].str.strip().eq('').mean())
    return features(selected,target,missing)


def predictions(model,x):
    design = (np.asarray(x)-model['mean'])/model['scale']
    return design @ np.asarray(model['weights']).T + model['intercept']


def fit_update(model,x,y):
    # Regularize toward the public coefficients, including the intercept.
    design = np.column_stack(((x-model['mean'])/model['scale'],np.ones(len(x))))
    residual = y-predictions(model,x)
    correction = np.linalg.solve(design.T@design+8*np.eye(design.shape[1]),design.T@residual)
    return dict(model,weights=(np.asarray(model['weights'])+correction[:-1].T).tolist(),
                intercept=(np.asarray(model['intercept'])+correction[-1]).tolist())


def evaluate(rows,model):
    groups = np.array([row['family'] for row in rows])
    result = dict(base=model['id'],trials=len(rows),sources=len(set(groups)),promoted=False)
    if result['sources']<3:
        return result
    x = np.array([row['x'] for row in rows])
    y = np.array([row['y'] for row in rows])
    # Derive fold fits by subtracting each source's sufficient statistics.
    design = np.column_stack(((x-model['mean'])/model['scale'],np.ones(len(x))))
    base = predictions(model,x)
    residual = y-base
    a = design.T@design+8*np.eye(design.shape[1])
    b = design.T@residual
    errors = []
    for family in set(groups):
        subset = groups==family
        z = design[subset]
        adjustment = np.linalg.solve(a-z.T@z,b-z.T@residual[subset])
        losses = y[subset]
        def regret(scores):
            return float(np.mean(losses[np.arange(len(z)),scores.argmin(1)]-losses.min(1)))
        errors.append([regret(base[subset]),regret(base[subset]+z@adjustment)])
    before,after = np.mean(errors,axis=0).tolist()
    result.update(public_regret=before,candidate_regret=after)
    if after+1e-6 < before:
        result.update(promoted=True,model=fit_update(model,x,y))
    return result


def state(db,pid,uid,lock=False):
    if lock:
        db.execute('INSERT INTO insightflow.scientific_models(project_id,actor_id) VALUES(%s,%s) ON CONFLICT DO NOTHING',(pid,uid))
    row = db.execute('SELECT enabled,metrics,revision FROM insightflow.scientific_models WHERE project_id=%s AND actor_id=%s'+
                     (' FOR UPDATE' if lock else ''),(pid,uid)).fetchone()
    return row or dict(enabled=False,metrics={},revision=0)


def current(db,pid,uid):
    record = state(db,pid,uid)
    metrics = record['metrics']
    model = public()
    if record['enabled'] and metrics.get('promoted') and metrics['base']==model['id']:
        model = dict(metrics['model'],version='private-'+str(record['revision']))
    return model


def record(db,pid,uid,did,text,runs):
    if not runs or not uid or not state(db,pid,uid)['enabled']:
        return
    settings = state(db,pid,uid,True)
    if not settings['enabled']:
        return
    original = db.execute("""WITH RECURSIVE lineage AS (
        SELECT id,parent_id FROM insightflow.datasets WHERE project_id=%s AND id=%s
        UNION ALL SELECT d.id,d.parent_id FROM insightflow.datasets d JOIN lineage l ON l.parent_id=d.id
        WHERE d.project_id=%s)
        SELECT csv_text FROM insightflow.datasets WHERE id IN (SELECT id FROM lineage WHERE parent_id IS NULL)""",
        (pid,did,pid)).fetchone()
    if not original:
        return
    family = hashlib.sha256(original['csv_text'].replace('\r\n','\n').strip().encode()).hexdigest()
    frame = parse(text)
    changed = False
    for run in runs:
        target,inputs = run['target'],run['predictors']
        scale = numeric(frame[target]).std()
        if not np.isfinite(scale) or scale<=0:
            continue
        by_method = {s['method']:s['validation_mae']/scale for s in run['scores']}
        x = vector(frame,target,inputs)
        y = [float(by_method[m]) for m in METHODS]
        if not np.isfinite(x+y).all():
            continue
        # Repeat submissions and identical reuploads cannot add weight.
        key = hashlib.sha256(json.dumps([family,target,sorted(inputs),x,y]).encode()).hexdigest()
        inserted = db.execute("""INSERT INTO insightflow.scientific_trials(project_id,actor_id,family,signature,x,y)
            VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING signature""",
            (pid,uid,family,key,Jsonb(x),Jsonb(y))).fetchone()
        changed |= bool(inserted)
    if changed:
        rows = db.execute("""SELECT family,x,y FROM insightflow.scientific_trials
            WHERE project_id=%s AND actor_id=%s ORDER BY id DESC LIMIT 500""",(pid,uid)).fetchall()
        metrics = evaluate(rows,public())
        db.execute("""UPDATE insightflow.scientific_models SET metrics=%s,revision=revision+1
                      WHERE project_id=%s AND actor_id=%s""",(Jsonb(metrics),pid,uid))


def safely_record(db,*args):
    import logging
    try:
        with db.transaction():
            record(db,*args)
    except Exception:
        logging.exception('Scientific update skipped; experiment results retained')
