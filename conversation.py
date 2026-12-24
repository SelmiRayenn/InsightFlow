"""Validated choices for the conversational workspace; actions require user clicks."""
import re
from pydantic import BaseModel, Field
from typing import Literal


class Turn(BaseModel):
    role: Literal['user', 'assistant']
    content: str = Field(max_length=4000)


def action_choices(question, summary):
    text = question.lower()
    # Match separate terms so 'model' never triggers mode imputation.
    terms = set(re.findall(r'\w+', text))
    columns = summary['columns']
    named = [column for column in columns if re.search(r'(?<!\w)' + re.escape(column['name'].lower()) + r'(?!\w)', text)]
    candidates = named or [column for column in columns if column['missing']][:3]
    actions = []
    def add(label, **values):
        actions.append({'id': str(len(actions)), 'label': label, **values})
    if 'duplicate' in text and not re.search(r"(?:don't|do not|keep|preserve).{0,25}duplicate", text):
        add('Preview duplicate removal', type='transform', operation='remove_duplicates', column=None)
    for column in candidates[:5]:
        if terms.intersection({'mean', 'median', 'mode', 'fill', 'missing', 'clean', 'impute', 'imputation'}):
            if re.search(r'(?:^|[_ .-])(id|uuid|guid|index|record|identifier|email|phone|zip|postcode)(?:$|[_ .-])', re.sub(r'([a-z])([A-Z])', r'\1_\2', column['name']).lower()):
                continue
            if 'median' in text and column['type'] == 'numeric':
                add(f"Preview median filling · {column['name']}", type='transform', operation='median', column=column['name'])
            elif 'mean' in text and column['type'] == 'numeric':
                add(f"Preview mean filling · {column['name']}", type='transform', operation='mean', column=column['name'])
            elif 'mode' in terms or column['type'] == 'text':
                add(f"Preview most-frequent filling · {column['name']}", type='transform', operation='mode', column=column['name'])
            elif summary.get('rows', 0) - column['missing'] >= 30 and column['missing']:
                add(f"Compare filling methods · {column['name']}", type='navigate', tab='Clean', column=column['name'])
            elif column['missing']:
                add(f"Review missing cells · {column['name']}", type='navigate', tab='Clean', column=column['name'])
        if any(word in text for word in ('trim', 'space')):
            add(f"Preview trimming · {column['name']}", type='transform', operation='trim_text', column=column['name'])
    destinations = [('Explore', ('chart', 'plot', 'correl', 'distribution', 'explore'), 'Explore charts and relationships'),
                    ('Models', ('model', 'train', 'predict', 'classif'), 'Configure a model experiment'),
                    ('Review', ('review', 'approve', 'reject'), 'Open version review'),
                    ('History', ('undo', 'history', 'previous', 'version'), 'Open version history')]
    for tab, keywords, label in destinations:
        if any(word in text for word in keywords):
            add(label, type='navigate', tab=tab, column=named[0]['name'] if named else None)
    if any(word in text for word in ('report', 'pdf', 'export')):
        add('Export this version as PDF', type='report')
    if not actions:
        add('Inspect data quality', type='navigate', tab='Overview')
        add('Choose cleaning options', type='navigate', tab='Clean')
        add('Explore charts', type='navigate', tab='Explore')
    return actions
