from conversation import action_choices


def test_explicit_median_request_proposes_a_preview():
    summary = {'columns': [{'name':'age','type':'numeric','missing':4}]}
    actions = action_choices('Fill age with the median', summary)
    assert actions == [{'id':'0','label':'Preview median filling · age','type':'transform','operation':'median','column':'age'}]


def test_negated_duplicate_request_does_not_offer_removal():
    actions = action_choices('Keep duplicates and show charts', {'columns':[]})
    assert all(action.get('operation') != 'remove_duplicates' for action in actions)
    assert any(action.get('tab') == 'Explore' for action in actions)


def test_column_names_are_matched_as_whole_words():
    actions = action_choices('Explain average values', {'columns':[{'name':'age','type':'numeric','missing':0}]})
    assert all(action.get('column') != 'age' for action in actions)


def test_model_does_not_imply_mode_and_ids_are_not_imputed():
    summary = {'rows': 100, 'columns': [{'name':'customerId','type':'numeric','missing':2},
                                       {'name':'balance','type':'numeric','missing':3}]}
    assert [a['tab'] for a in action_choices('Train a model',summary)] == ['Models']
    actions = action_choices('Compare ways to fill missing values',summary)
    assert [a.get('column') for a in actions] == ['balance']
