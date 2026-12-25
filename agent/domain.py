"""Objective-aware column context for agent plans.

The annotation corpus is provisional. It is used to surface safeguards and
questions, never to silently remove data or replace measured experiments.
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
ANNOTATIONS = ROOT / 'sample-data' / 'domains' / 'annotations.csv'

def _words(value):
    return set(re.findall(r"[a-z0-9]+", str(value).lower()))

def context(goal, columns):
    names = set(columns)
    requested = _words(goal)
    rows = []
    if ANNOTATIONS.exists():
        with ANNOTATIONS.open(encoding='utf-8-sig', newline='') as source:
            rows = list(csv.DictReader(source))
    matched = []
    for row in rows:
        if row['column'] not in names:
            continue
        question_words = _words(row['research_objective'])
        overlap = len(requested & question_words)
        if overlap or any(word in requested for word in _words(row['column'])):
            matched.append((overlap, row))
    if matched:
        matched.sort(key=lambda item: (item[0], int(item[1]['importance'])), reverse=True)
        selected_id = matched[0][1]['objective_id']
        selected = [row for _, row in matched if row['objective_id'] == selected_id]
    else:
        selected_id, selected = None, []
    protected = [row['column'] for row in selected if row['importance'] == '5']
    restricted = [row['column'] for row in selected if row['role'] == 'restricted']
    supporting = [row['column'] for row in selected if row['importance'] == '4']
    return {
        'objective_id': selected_id,
        'domain': selected[0]['domain'] if selected else None,
        'research_objective': selected[0]['research_objective'] if selected else None,
        'protected_columns': sorted(set(protected) & names),
        'supporting_columns': sorted(set(supporting) & names),
        'restricted_columns': sorted(set(restricted) & names),
        'provisional': bool(selected),
    }
