"""Bounded LangGraph workflow. Proposed values are never committed by the worker."""
import asyncio
import logging
import re
import os
import json
import httpx
from typing import TypedDict
from psycopg.types.json import Jsonb
from account_models import connect
from projects import membership


class State(TypedDict, total=False):
    summary: dict
    pending: list
    steps: list
    notes: list
    model: dict
    trace: list
    intent: dict


async def interpret(goal, columns):
    """Constrain model output to existing column names and advisory settings."""
    token = os.getenv('INSIGHTFLOW_LOCAL_TOKEN')
    url, key, model = (os.getenv(k) for k in ('LLM_API_URL','LLM_API_KEY','LLM_MODEL'))
    if token:
        url,key,model='http://127.0.0.1:18084/v1/chat/completions',token,'insightflow'
    if not (url and key and model):
        return {}
    messages = [
        {'role':'system','content':'Interpret a cleaning request. Return only JSON with target (explicit classification target or null), exclude (array of columns explicitly protected), and only (array of columns explicitly requested for cleaning, empty for general cleaning). Never guess names. Example: {"target":null,"exclude":[],"only":[]}.'},
        {'role':'user','content':json.dumps(dict(goal=goal,columns=columns))}]
    try:
        async with httpx.AsyncClient(timeout=20,trust_env=not bool(token)) as client:
            response=await client.post(url,headers={'Authorization':'Bearer '+key},json={
                'model':model,'messages':messages,'max_tokens':180,'temperature':0,
                'response_format':{'type':'json_object'}})
        response.raise_for_status()
        data=json.loads(response.json()['choices'][0]['message']['content'])
        allowed=[c for c in columns if c.casefold() in goal.casefold()]
        if not isinstance(data,dict) or not all(isinstance(data.get(k),list) for k in ('exclude','only')):
            return {}
        return dict(target=data.get('target') if data.get('target') in allowed else None,
                    exclude=[c for c in allowed if c in data['exclude']],
                    only=[c for c in allowed if c in data['only'] and c!=data.get('target')])
    except (httpx.HTTPError,ValueError,TypeError,KeyError,IndexError):
        return {}


async def plan(text, goal, progress=lambda stage: None):
    from langgraph.graph import START, END, StateGraph
    from agent_tools import science, session_for, call
    async with session_for(science(text)) as session:
        async def inspect(state):
            progress('Inspecting data quality')
            summary=await call(session,'inspect_quality')
            progress('Interpreting your goal')
            intent=await interpret(goal,[c['name'] for c in summary['columns']])
            return dict(summary=summary,intent=intent,trace=['inspect_quality'])

        def decide(state):
            summary = state['summary']
            cols = summary['columns']
            steps, pending, notes = [], [], []
            instruction = goal.lower()
            intent = state['intent']
            notes.append('Model-assisted plan' if intent else 'Rule-based plan')
            modeling = re.search(r'predict|classif|train|model',instruction) and not re.search(r"(?:do not|don't|without|skip|no)\s+(?:train|predict|model|classif)",instruction)
            targets = [c['name'] for c in cols if re.search(r'(?<!\w)'+re.escape(c['name'].lower())+r'(?!\w)',instruction)]
            label = (targets[0] if len(targets)==1 else intent.get('target')) if modeling else None
            if modeling and not label:
                notes.append('Name one classification target in your request to include model training.')
            excluded = {c['name'] for c in cols if c['identifier'] or c['name']==label}
            excluded.update(intent.get('exclude',[]))
            excluded.update(c['name'] for c in cols if re.search(r'(?:keep|skip|exclude|ignore|leave)\s+'+re.escape(c['name'].lower())+r'\b',instruction))
            inputs = [c['name'] for c in cols if c['name'] not in excluded and c['unique']>1
                      and c['missing']==0 and (c['type']=='numeric' or c['unique']<=30)]
            if excluded:
                notes.append('Protected columns: '+', '.join(sorted(excluded)))
            for c in cols:
                name = c['name']
                if name in excluded or (intent.get('only') and name not in intent['only']):
                    continue
                if c['trim']:
                    steps.append(dict(operation='trim_text',column=name,count=c['trim']))
                if not c['missing']:
                    continue
                known = summary['rows']-c['missing']
                if not known:
                    notes.append(name+' has no observed values. Left unchanged.')
                    continue
                if c['type']=='numeric' and known>=30 and inputs and len(pending)<5:
                    pending.append((name,inputs[:10]))
                else:
                    steps.append(dict(operation='median' if c['type']=='numeric' else 'mode',column=name,count=c['missing']))
                    notes.append(name+': simple baseline only. Check whether filling is appropriate.')
            if summary['duplicate_rows'] and not intent.get('only') and not re.search(r"(keep|skip|preserve|leave|do not|don't).*duplicate",instruction):
                steps.append(dict(operation='remove_duplicates',column=None,count=summary['duplicate_rows']))
            model = {}
            if label:
                col = next(c for c in cols if c['name']==label)
                if not col['identifier'] and not col['missing'] and 2<=col['unique']<=20 and inputs:
                    model = dict(kind='classification',target=label,predictors=inputs[:10])
                else:
                    notes.append('Classification needs a complete categorical target and eligible inputs.')
            return dict(steps=steps,pending=pending,notes=notes,model=model)

        async def compare(state):
            name, inputs = state['pending'][0]
            progress('Comparing four methods for '+name)
            try:
                result = await call(session,'compare_methods',target=name,predictors=inputs)
                step = dict(operation='experiment',column=name,**result)
                notes = state['notes']
            except ValueError:
                step = dict(operation='median',column=name,count=next(c['missing'] for c in state['summary']['columns'] if c['name']==name))
                notes = state['notes']+[name+': comparison unavailable. Review the median fallback.']
            return dict(steps=state['steps']+[step],notes=notes,pending=state['pending'][1:],
                        trace=state['trace']+['compare_methods: '+name])

        graph = StateGraph(State)
        graph.add_node('inspect',inspect)
        graph.add_node('decide',decide)
        graph.add_node('compare',compare)
        graph.add_edge(START,'inspect')
        graph.add_edge('inspect','decide')
        for node in ('decide','compare'):
            graph.add_conditional_edges(node,lambda s:'compare' if s['pending'] else END)
        result = await graph.compile().ainvoke({})
        result.pop('pending')
        summary = result.pop('summary')
        result['rows'] = summary['rows']
        result['steps'].sort(key=lambda s: s['operation']=='remove_duplicates')
        return result


def process_plan():
    with connect() as db:
        db.execute("""UPDATE insightflow.agent_runs SET status='failed',stage='Worker interrupted. Retry the plan.'
                   WHERE status='running' AND updated_at<now()-interval '15 minutes'""")
        row = db.execute("""SELECT a.*,d.csv_text,d.project_id FROM insightflow.agent_runs a
            JOIN insightflow.datasets d ON d.id=a.dataset_id WHERE a.status='queued'
            ORDER BY a.created_at LIMIT 1 FOR UPDATE OF a SKIP LOCKED""").fetchone()
        if not row:
            return False
        db.execute("UPDATE insightflow.agent_runs SET status='running',updated_at=now() WHERE id=%s",(row['id'],))
    def update(stage,status='running',result=None):
        with connect() as db:
            db.execute("""UPDATE insightflow.agent_runs SET stage=%s,status=%s,plan=%s,updated_at=now()
                WHERE id=%s AND status='running'""",(stage,status,Jsonb(result or {}),row['id']))
    try:
        with connect() as db:
            if membership(db,row['project_id'],str(row['actor_id']))['role']=='reviewer':
                raise ValueError('Read-only project')
        result = asyncio.run(plan(row['csv_text'],row['goal'],update))
        update('Review your plan','review',result)
    except Exception:
        logging.exception('Agent run failed')
        update('Could not prepare the plan. Check the worker log and retry.','failed')
    return True
