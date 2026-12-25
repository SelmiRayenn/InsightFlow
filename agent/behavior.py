"""Private online choice model. Only confirmed decisions become observations."""
from collections import Counter
from psycopg.types.json import Jsonb


def read(db, project, actor, lock=False):
    key = (project, actor)
    if lock:
        db.execute("""INSERT INTO insightflow.preferences(project_id,actor_id) VALUES (%s,%s)
                    ON CONFLICT DO NOTHING""", key)
    result = db.execute("""SELECT enabled,counts FROM insightflow.preferences
        WHERE project_id=%s AND actor_id=%s""" + (' FOR UPDATE' if lock else ''), key).fetchone()
    return result or {'enabled': True, 'counts': {}}


def save(db, project, actor, state):
    db.execute("""UPDATE insightflow.preferences SET enabled=%s,counts=%s
        WHERE project_id=%s AND actor_id=%s""",
        (state['enabled'], Jsonb(state['counts']), project, actor))


def context(step):
    op = step['operation']
    group = 'numeric fill' if op in ('experiment','median','mean') else op
    return group+' · '+(step.get('column') or 'all rows')


def learn(db, project, actor, steps, choices):
    state = read(db, project, actor, True)
    if not state['enabled']:
        return
    for step, choice in zip(steps, choices):
        counts = state['counts'].setdefault(context(step), {})
        counts[choice] = counts.get(choice, 0) + 1
    save(db, project, actor, state)


def personalize(steps, memory):
    for step in steps:
        op = step['operation']
        step['default'] = 'skip' if op=='remove_duplicates' else op
        if step.get('explicit') or not memory.get('enabled'):
            continue
        counts = Counter(memory['counts'].get(context(step), {}))
        if not counts:
            continue
        choice, n = counts.most_common(1)[0]
        # Smoothed majority. A single decision can never change a default.
        if n < 2 or (n+1)/(sum(counts.values())+2) < .67:
            continue
        if choice in (op,'skip') or (choice in ('mean','median') and op in ('median','mean','experiment')):
            step['default'] = choice
            step['reason'] = f'Your choice in {n} of {sum(counts.values())} previous decisions here: {choice}.'
    return steps
