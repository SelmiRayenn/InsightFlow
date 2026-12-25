"""Private per-user plans, replayable approvals and public dataset imports."""
import asyncio
from agent import behavior
from meta_learning import online
from uuid import UUID, uuid4
from fastapi import Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from backend.account_models import database
from backend.projects import membership
from data_science.engine import apply_fills, manual_clean, parse


class Goal(BaseModel):
    goal: str = Field(min_length=1,max_length=2000)


class Decision(BaseModel):
    choices: list[str] = Field(max_length=110)
    train: bool = False
    reject: bool = False


def visible(row):
    if not row:
        return None
    for step in row['plan'].get('steps',[]):
        step.pop('fills',None)
    return row


def register(router,signed_in):
    from backend.workbench import editor, dataset_row, create_version, audit

    @router.get('/learning/me')
    def learning(pid:UUID,user=Depends(signed_in),db=Depends(database)):
        membership(db,pid,user['id'])
        state = online.state(db,pid,user['id'])
        state['metrics'].pop('model',None)
        state['active'] = online.current(db,pid,user['id']).get('version','public-v1')
        return state

    @router.put('/learning/me')
    def configure(pid:UUID,enabled:bool,reset:bool=False,user=Depends(signed_in),db=Depends(database)):
        editor(membership(db,pid,user['id']))
        online.state(db,pid,user['id'],True)
        if reset:
            db.execute('DELETE FROM insightflow.scientific_models WHERE project_id=%s AND actor_id=%s',(pid,user['id']))
        else:
            db.execute('UPDATE insightflow.scientific_models SET enabled=%s WHERE project_id=%s AND actor_id=%s',
                       (enabled,pid,user['id']))
        return learning(pid,user,db)

    @router.get('/preferences/me')
    def preferences(pid:UUID,user=Depends(signed_in),db=Depends(database)):
        membership(db,pid,user['id'])
        return behavior.read(db,pid,user['id'])

    @router.put('/preferences/me')
    def settings(pid:UUID,enabled:bool,reset:bool=False,user=Depends(signed_in),db=Depends(database)):
        membership(db,pid,user['id'])
        state = behavior.read(db,pid,user['id'],True)
        state['enabled'] = enabled
        if reset:
            state['counts'] = {}
        behavior.save(db,pid,user['id'],state)
        return state

    @router.get('/{did}/thread')
    def thread(pid:UUID,did:UUID,user=Depends(signed_in),db=Depends(database)):
        membership(db,pid,user['id'])
        dataset_row(db,pid,did)
        return db.execute("""SELECT question,answer FROM insightflow.turns WHERE dataset_id=%s AND actor_id=%s
                          ORDER BY id DESC LIMIT 30""",(did,user['id'])).fetchall()[::-1]

    @router.delete('/{did}/thread',status_code=204)
    def clear_thread(pid:UUID,did:UUID,user=Depends(signed_in),db=Depends(database)):
        membership(db,pid,user['id'])
        dataset_row(db,pid,did)
        db.execute('DELETE FROM insightflow.turns WHERE dataset_id=%s AND actor_id=%s',(did,user['id']))

    @router.post('/public/{name}/import')
    def public(pid: UUID,name: str,user=Depends(signed_in),db=Depends(database)):
        editor(membership(db,pid,user['id']))
        if name not in ('wine','iris','uci-wine-red'):
            raise HTTPException(404,'Unknown dataset')
        from mcp_servers.external_data import public_csv
        try:
            value = asyncio.run(public_csv(name))
            parse(value['csv_text'])
        except Exception:
            raise HTTPException(503,'Public source unavailable. Try a bundled dataset.') from None
        return create_version(db,pid,user['id'],name+'.csv',value['csv_text'],None,
                              dict(operation='import',source=value['source']),uuid4())

    @router.post('/{did}/agent',status_code=202)
    def start(pid:UUID,did:UUID,data:Goal,user=Depends(signed_in),db=Depends(database)):
        editor(membership(db,pid,user['id']))
        dataset_row(db,pid,did)
        row = db.execute("""INSERT INTO insightflow.agent_runs(dataset_id,actor_id,goal)
            VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *""",(did,user['id'],data.goal)).fetchone()
        if not row:
            raise HTTPException(409,'Review or dismiss your existing plan first.')
        audit(db,pid,user['id'],'agent_requested',dict(dataset_id=str(did),run=str(row['id'])))
        return row

    router.start_plan = start

    @router.get('/{did}/agent')
    def latest(pid:UUID,did:UUID,user=Depends(signed_in),db=Depends(database)):
        membership(db,pid,user['id'])
        row = db.execute("""SELECT a.* FROM insightflow.agent_runs a JOIN insightflow.datasets d ON d.id=a.dataset_id
            WHERE a.dataset_id=%s AND a.actor_id=%s AND d.project_id=%s ORDER BY a.created_at DESC LIMIT 1""",
            (did,user['id'],pid)).fetchone()
        return {'run':visible(row)}

    @router.post('/{did}/agent/{rid}')
    def approve(pid:UUID,did:UUID,rid:UUID,data:Decision,user=Depends(signed_in),db=Depends(database)):
        editor(membership(db,pid,user['id'],lock=True))
        source = dataset_row(db,pid,did)
        row = db.execute('SELECT * FROM insightflow.agent_runs WHERE id=%s AND dataset_id=%s AND actor_id=%s FOR UPDATE',
                         (rid,did,user['id'])).fetchone()
        if not row:
            raise HTTPException(404,'Plan not found')
        if row['status']=='approved':
            return {'id':row['output_id']}
        if row['status'] not in ('review','queued','running'):
            raise HTTPException(409,'Plan has ended.')
        if data.reject:
            if row['status']=='review':
                steps = row['plan']['steps']
                behavior.learn(db,pid,user['id'],steps,['skip']*len(steps))
            db.execute("UPDATE insightflow.agent_runs SET status='rejected',stage='Dismissed' WHERE id=%s",(rid,))
            audit(db,pid,user['id'],'agent_rejected',dict(run=str(rid)))
            return {'id':did}
        plan = row['plan']
        critic = plan.get('critic', {})
        if critic.get('blocked'):
            raise HTTPException(409, 'Critic requires plan revision: ' + '; '.join(critic['blocked']))
        if row['status']!='review' or len(data.choices)!=len(plan['steps']):
            raise HTTPException(409,'Refresh your plan before applying.')
        text,recipe = source['csv_text'],[]
        for choice,step in zip(data.choices,plan['steps']):
            if choice=='skip':
                continue
            op = step['operation']
            if choice!=op and not (op in ('experiment','median','mean') and choice in ('mean','median')):
                raise HTTPException(422,'Unsupported change')
            if choice=='experiment':
                text = apply_fills(text,step)
            else:
                text = manual_clean(text,choice,step['column'])['csv_text']
            recipe.append(dict(column=step['column'],operation=choice,method=step.get('method') if choice=='experiment' else choice))
        if not recipe and not (data.train and plan['model']):
            raise HTTPException(422,'Select a change or dismiss this plan.')
        behavior.learn(db,pid,user['id'],plan['steps'],data.choices)
        output = create_version(db,pid,user['id'],source['name'],text,did,
                    dict(operation='agent',steps=recipe),rid)['id'] if recipe else did
        if data.train and plan['model']:
            db.execute("""INSERT INTO insightflow.experiments(project_id,dataset_id,kind,config,created_by)
                VALUES (%s,%s,'classification',%s,%s)""",(pid,output,Jsonb(plan['model']),user['id']))
        db.execute("UPDATE insightflow.agent_runs SET status='approved',stage='Approved',output_id=%s WHERE id=%s",(output,rid))
        audit(db,pid,user['id'],'agent_approved',dict(run=str(rid),output=str(output),training=data.train))
        return {'id':output}
