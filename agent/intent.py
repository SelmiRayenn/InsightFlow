"""Validated choices for the conversational workspace; actions require user clicks."""
import re
from pydantic import BaseModel, Field
from typing import Literal


class Turn(BaseModel):
    role: Literal['user', 'assistant']
    content: str = Field(max_length=4000)



def wants_plan(question):
    text = question.strip().lower()
    if re.match(r"^(?:what|why|which|how|explain|describe|is |are |show|do not|don't|never|should )", text):
        return False
    return bool(re.search(r"\b(?:prepare|clean|cleaning plan|impute|fill|replace|deduplicate|remove|trim|train|predict|classify|build a model|compare methods|compare ways)\b", text))
