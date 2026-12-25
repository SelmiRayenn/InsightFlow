"""Deterministic safety checks for agent proposals."""
import re

def review(summary, domain, steps, model):
    columns = {column['name']: column for column in summary.get('columns', [])}
    protected = set(domain.get('protected_columns', []))
    restricted = set(domain.get('restricted_columns', []))
    warnings = []
    blocked = []
    for step in steps:
        column = step.get('column')
        if column in protected and step.get('operation') in {'remove', 'drop', 'remove_duplicates'}:
            blocked.append(f'{column}: protected by the stated research objective')
        if column in restricted:
            blocked.append(f'{column}: restricted for the selected research objective')
        for predictor in step.get('predictors', []):
            if predictor in protected and predictor == model.get('target'):
                blocked.append(f'{predictor}: target cannot be a predictor')
    identifiers = [name for name, item in columns.items() if item.get('identifier')]
    if model:
        leaked = set(model.get('predictors', [])) & (set(identifiers) | restricted)
        if leaked:
            blocked.append('Potential leakage in predictors: ' + ', '.join(sorted(leaked)))
    if protected:
        warnings.append('Protected columns require user review before any transformation.')
    warnings.append('Domain ratings are provisional and do not replace measured validation.')
    return {'status': 'blocked' if blocked else 'review', 'blocked': blocked, 'warnings': warnings}
