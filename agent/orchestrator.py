"""Bounded LangGraph workflow. Proposed values are never committed by the worker."""
import asyncio
import logging
import re
import os
import json
import httpx
from typing import TypedDict
from psycopg.types.json import Jsonb
from backend.account_models import connect
from backend.projects import membership


class State(TypedDict, total=False):
    summary: dict
    pending: list
    steps: list
    notes: list
    model: dict
    trace: list
    intent: dict


from llm.provider import interpret
from agent import behavior
from meta_learning import online
from agent.domain import context as domain_context
from agent.critic import review as critic_review

async def plan(text, goal, progress=lambda stage: None, memory=None, ranker=None):
    from langgraph.graph import START, END, StateGraph
    from mcp_servers.science import science
    from mcp_servers.client import session_for, call
    async with session_for(science(text,ranker)) as session:
        async def inspect(state):
            progress('Inspecting data quality')
            summary=await call(session,'inspect_quality')
            progress('Interpreting your goal')
            intent=await interpret(goal,[c['name'] for c in summary['columns']])
            domain=domain_context(goal,[c['name'] for c in summary['columns']])
            return dict(summary=summary,intent=intent,domain=domain,trace=['inspect_quality','domain_context'])

        def decide(state):
            summary = state['summary']
            cols = summary['columns']
            steps, pending, notes = [], [], []
            instruction = goal.lower()
            intent = state['intent']
            domain = state.get('domain', {})
            notes.append('Model-assisted plan' if intent else 'Rule-based plan')
            if domain.get('research_objective'):
                notes.append('Research objective: '+domain['research_objective'])
            if domain.get('protected_columns'):
                notes.append('Domain-protected columns: '+', '.join(domain['protected_columns']))
            modeling = re.search(r'predict|classif|train|model',instruction) and not re.search(r"(?:do not|don't|without|skip|no)\s+(?:train|predict|model|classif)",instruction)
            targets = [c['name'] for c in cols if re.search(r'(?<!\w)'+re.escape(c['name'].lower())+r'(?!\w)',instruction)]
            explicit = [name for name in targets if re.search(
                r'\b(?:predict|classify|target)\s+(?:the\s+)?[`"\']?'+re.escape(name.lower())+r'(?!\w)',instruction)]
            label = (explicit[0] if len(explicit)==1 else intent.get('target')) if modeling else None
            if modeling and not label and len(targets)==1 and not re.search(r'exclude|skip|ignore|leave|keep',instruction):
                label = targets[0]
            if modeling and not label:
                notes.append('Which column should I predict? Dismiss and resend with “predict” followed by one exact column name. No changes proposed.')
                return dict(steps=[],pending=[],notes=notes,model={})
            excluded = {c['name'] for c in cols if c['identifier'] or c['name']==label}
            excluded.update(domain.get('restricted_columns', []))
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
                scores = sorted(result['scores'],key=lambda s:s['validation_mae'])
                winner = scores[0]
                notes = state['notes'] + [f"{name}: predicted {result['ranking'][0]} first. "
                    f"{winner['method']} had the lowest validation MAE ({winner['validation_mae']:.4g})."]
                if scores[1]['validation_mae'] <= winner['validation_mae'] * 1.05 + 1e-12:
                    notes.append(f"{name}: {scores[1]['method']} was within 5% of the winner. "
                                 "This split gives little reason to prefer one over the other.")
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
        result['domain'] = result.pop('domain', {})
        result['steps'].sort(key=lambda s: s['operation']=='remove_duplicates')
        from agent.policy import constrain
        result['steps'] = constrain(goal,result['steps'])
        result['steps'] = behavior.personalize(result['steps'],memory or {})
        result['critic'] = critic_review(summary, result['domain'], result['steps'], result.get('model', {}))
        if result['critic']['blocked']:
            result['notes'] += ['Critic blocked automatic execution: ' + '; '.join(result['critic']['blocked'])]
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
            changed = db.execute("""UPDATE insightflow.agent_runs SET stage=%s,status=%s,plan=%s,updated_at=now()
                WHERE id=%s AND status='running'""",(stage,status,Jsonb(result or {}),row['id']))
            if changed.rowcount and status=='review':
                online.safely_record(db,row['project_id'],row['actor_id'],row['dataset_id'],row['csv_text'],
                                     [step for step in result['steps'] if step.get('scores')])
    try:
        with connect() as db:
            if membership(db,row['project_id'],str(row['actor_id']))['role']=='reviewer':
                raise ValueError('Read-only project')
            ranker = online.current(db,row['project_id'],row['actor_id'])
            memory = behavior.read(db,row['project_id'],row['actor_id'])
        result = asyncio.run(plan(row['csv_text'],row['goal'],update,memory,ranker))
        update('Review your plan','review',result)
    except Exception:
        logging.exception('Agent run failed')
        update('Could not prepare the plan. Check the worker log and retry.','failed')
    return True
