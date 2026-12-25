"""Explicit instructions outrank learned preferences and broad model suggestions."""
import re


def constrain(goal, steps):
    text = goal.casefold()
    fill = re.search(r'\b(fill|impute|missing|median|mean|mode)\b',text)
    trim = re.search(r'\b(trim|whitespace|spaces)\b',text)
    duplicates = 'duplicate' in text
    broad = re.search(r'\b(clean|prepare|cleaning plan)\b',text)
    names = {step['column'] for step in steps if step['column'] and
             re.search(r'(?<!\w)'+re.escape(step['column'].casefold())+r'(?!\w)',text)}
    output = []
    for step in steps:
        op = step['operation']
        if op=='remove_duplicates':
            if duplicates or broad:
                output.append(step)
            continue
        if names and (fill or trim) and step['column'] not in names:
            continue
        if op=='trim_text':
            if trim or broad:
                output.append(step)
            continue
        if not (fill or broad):
            continue
        if re.search(r"(do not|don't|never|without)\s+(?:fill|imput|replac)",text):
            continue
        requested = re.findall(r'\b(mean|median)\b',text)
        if len(requested)==1 and op in ('experiment','median') and not re.search(r"don't|do not|avoid|compare|without",text):
            step = dict(column=step['column'],count=step['count'],operation=requested[0],explicit=True)
        output.append(step)
    return output
