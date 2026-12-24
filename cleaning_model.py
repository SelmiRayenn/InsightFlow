"""Small, inspectable data-cleaning prototype with an optional LLM intent adapter.

Raw CSV files stay in the application unless an LLM gateway is explicitly configured.
Only a compact, non-sensitive dataset profile is sent to that gateway.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
from collections import Counter
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field

MAX_CSV_BYTES = 1_000_000
MAX_ROWS = 5_000
ALLOWED_ACTIONS = {
    "remove_duplicate_rows",
    "trim_text",
    "fill_missing_numeric_median",
    "fill_missing_text_mode",
}


class CleaningAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    csv_text: str = Field(min_length=1, max_length=MAX_CSV_BYTES)


class CleaningIntentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=1_000)
    profile: dict[str, Any]


class CleaningApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    csv_text: str = Field(min_length=1, max_length=MAX_CSV_BYTES)
    actions: list[dict[str, Any]] = Field(max_length=50)


def _infer_type(values: list[str]) -> str:
    non_empty = [value.strip() for value in values if value.strip()]
    if not non_empty:
        return "empty"
    if all(re.fullmatch(r"[-+]?\d+", value) for value in non_empty):
        return "integer"
    if all(re.fullmatch(r"[-+]?(?:\d+\.\d+|\d+\.\d*|\.\d+)", value) for value in non_empty):
        return "number"
    return "text"


def analyze_csv(csv_text: str) -> dict[str, Any]:
    if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        raise ValueError("CSV is too large for this prototype (maximum 1 MB).")
    try:
        rows = list(csv.reader(io.StringIO(csv_text)))
    except csv.Error as error:
        raise ValueError("The CSV could not be read. Check quotes and column separators.") from error
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if len(rows) < 2:
        raise ValueError("Add a header row and at least one data row.")
    if len(rows) - 1 > MAX_ROWS:
        raise ValueError("CSV has too many rows for this prototype (maximum 5,000 rows).")
    headers = [header.strip() or f"Column {index + 1}" for index, header in enumerate(rows[0])]
    if len(set(headers)) != len(headers):
        raise ValueError("Column names must be unique before analysis.")
    width = len(headers)
    data = [(row + [""] * width)[:width] for row in rows[1:]]
    columns = []
    actions = []
    for index, header in enumerate(headers):
        values = [row[index] for row in data]
        missing = sum(not value.strip() for value in values)
        kind = _infer_type(values)
        columns.append({"name": header, "type": kind, "missing": missing, "rows": len(data)})
        if missing:
            actions.append({
                "action": "fill_missing_numeric_median" if kind in {"integer", "number"} else "fill_missing_text_mode",
                "column": header,
                "reason": f"{missing} missing value{'s' if missing != 1 else ''}",
            })
        if kind == "text" and any(value != value.strip() for value in values if value):
            actions.append({"action": "trim_text", "column": header, "reason": "leading or trailing spaces detected"})
    duplicates = len(data) - len({tuple(row) for row in data})
    if duplicates:
        actions.insert(0, {"action": "remove_duplicate_rows", "column": None, "reason": f"{duplicates} duplicate row{'s' if duplicates != 1 else ''}"})
    return {
        "rows": len(data),
        "columns": columns,
        "duplicate_rows": duplicates,
        "suggested_actions": actions,
        "data_shared_with_llm": False,
    }


def _parse_csv(csv_text: str) -> tuple[list[str], list[list[str]]]:
    if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        raise ValueError("CSV is too large for this prototype (maximum 1 MB).")
    try:
        rows = list(csv.reader(io.StringIO(csv_text)))
    except csv.Error as error:
        raise ValueError("The CSV could not be read. Check quotes and column separators.") from error
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if len(rows) < 2:
        raise ValueError("Add a header row and at least one data row.")
    headers = [header.strip() or f"Column {index + 1}" for index, header in enumerate(rows[0])]
    if len(set(headers)) != len(headers):
        raise ValueError("Column names must be unique before cleaning.")
    width = len(headers)
    return headers, [(row + [""] * width)[:width] for row in rows[1:]]


def apply_cleaning(csv_text: str, requested_actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply only actions detected by the local profiler; LLM output is never executable."""
    profile = analyze_csv(csv_text)
    allowed = {(item["action"], item.get("column")) for item in profile["suggested_actions"]}
    actions = [item for item in requested_actions if (item.get("action"), item.get("column")) in allowed]
    headers, data = _parse_csv(csv_text)
    before_rows = len(data)
    applied = []
    for item in actions:
        action, column = item["action"], item.get("column")
        if action == "remove_duplicate_rows":
            unique, seen = [], set()
            for row in data:
                key = tuple(row)
                if key not in seen:
                    unique.append(row)
                    seen.add(key)
            if len(unique) != len(data):
                data = unique
                applied.append(item)
        elif column in headers:
            index = headers.index(column)
            if action == "trim_text":
                data = [row[:index] + [row[index].strip()] + row[index + 1:] for row in data]
                applied.append(item)
            elif action == "fill_missing_numeric_median":
                values = sorted(float(row[index].strip()) for row in data if row[index].strip())
                if values:
                    middle = len(values) // 2
                    median = values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2
                    replacement = str(int(median)) if median.is_integer() else str(median)
                    data = [row[:index] + [replacement if not row[index].strip() else row[index]] + row[index + 1:] for row in data]
                    applied.append(item)
            elif action == "fill_missing_text_mode":
                values = [row[index].strip() for row in data if row[index].strip()]
                if values:
                    replacement = Counter(values).most_common(1)[0][0]
                    data = [row[:index] + [replacement if not row[index].strip() else row[index]] + row[index + 1:] for row in data]
                    applied.append(item)
    output = io.StringIO(newline="")
    csv.writer(output).writerows([headers, *data])
    return {"csv_text": output.getvalue(), "applied_actions": applied, "rows_before": before_rows, "rows_after": len(data)}


def _rule_based_plan(prompt: str, profile: dict[str, Any]) -> dict[str, Any]:
    words = prompt.lower()
    selected = []
    for item in profile.get("suggested_actions", []):
        action = item.get("action")
        if action == "remove_duplicate_rows" and any(word in words for word in ("duplicate", "repeat", "unique")):
            selected.append(item)
        elif action.startswith("fill_missing") and any(word in words for word in ("missing", "empty", "null", "fill")):
            selected.append(item)
        elif action == "trim_text" and any(word in words for word in ("space", "trim", "clean text", "format")):
            selected.append(item)
    if not selected:
        selected = profile.get("suggested_actions", [])[:3]
    return {
        "mode": "rule_based",
        "summary": "I matched your request to safe, reviewable cleaning actions.",
        "actions": selected,
        "requires_review": True,
    }


def translate_intent(prompt: str, profile: dict[str, Any]) -> dict[str, Any]:
    """Translate user intent without ever granting the LLM access to raw CSV rows."""
    url, key, model = (os.getenv("LLM_API_URL"), os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL"))
    if not all((url, key, model)):
        return _rule_based_plan(prompt, profile)
    system = (
        "Return JSON only with keys summary and actions. Actions must be selected only from the supplied "
        "suggested_actions list. Never invent actions or include prose outside JSON."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps({"request": prompt, "profile": profile})},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    try:
        response = httpx.post(url, headers={"Authorization": f"Bearer {key}"}, json=payload, timeout=15)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        suggested = profile.get("suggested_actions", [])
        allowed = {(item.get("action"), item.get("column")) for item in suggested}
        actions = [item for item in parsed.get("actions", []) if (item.get("action"), item.get("column")) in allowed and item.get("action") in ALLOWED_ACTIONS]
        return {"mode": "llm", "summary": str(parsed.get("summary", "Suggested cleaning plan."))[:500], "actions": actions, "requires_review": True}
    except (httpx.HTTPError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return {**_rule_based_plan(prompt, profile), "llm_unavailable": True}
