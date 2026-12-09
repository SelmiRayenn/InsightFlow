import cleaning_model as cleaner


def test_profile_identifies_missing_values_duplicates_and_whitespace():
    profile = cleaner.analyze_csv("name,score\n Alice ,10\nAlice,10\nBob,\n")
    assert profile["rows"] == 3
    assert profile["duplicate_rows"] == 0
    assert any(item["action"] == "trim_text" and item["column"] == "name" for item in profile["suggested_actions"])
    assert any(item["action"] == "fill_missing_numeric_median" and item["column"] == "score" for item in profile["suggested_actions"])


def test_intent_translation_falls_back_to_a_safe_reviewable_plan(monkeypatch):
    monkeypatch.delenv("LLM_API_URL", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    profile = cleaner.analyze_csv("id\n1\n1\n")
    plan = cleaner.translate_intent("Remove duplicate rows", profile)
    assert plan["mode"] == "rule_based"
    assert plan["requires_review"] is True
    assert plan["actions"][0]["action"] == "remove_duplicate_rows"


def test_local_prototype_applies_only_profiled_actions_and_returns_csv():
    source = "name,score\n Alice ,10\nAlice,10\nAlice,10\nBob,\n"
    result = cleaner.apply_cleaning(source, [
        {"action": "remove_duplicate_rows", "column": None},
        {"action": "trim_text", "column": "name"},
        {"action": "fill_missing_numeric_median", "column": "score"},
        {"action": "delete_everything", "column": None},
    ])
    assert result["rows_before"] == 4
    assert result["rows_after"] == 3
    assert "delete_everything" not in {item["action"] for item in result["applied_actions"]}
    assert "Bob,10" in result["csv_text"]
