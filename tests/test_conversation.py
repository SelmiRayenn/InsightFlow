from agent.intent import wants_plan
from agent.policy import constrain
from agent.behavior import personalize


def test_read_only_requests_and_negations():
    assert not wants_plan('How should I clean my CSV?')
    assert not wants_plan('Do not remove duplicates')
    assert wants_plan('Fill age with median')


def test_instruction_overrides_preference():
    steps = [dict(column=name,operation='experiment',count=4) for name in ('age','salary')]
    steps = constrain('Fill age with median',steps)
    learned = {'enabled':True,'counts':{'numeric fill · age':{'mean':5}}}
    assert len(steps)==1
    assert personalize(steps,learned)[0]['default']=='median'


def test_scope_duplicate_removal():
    steps = [dict(column='income',operation='median',count=2),dict(column=None,operation='remove_duplicates')]
    assert constrain('Remove duplicates',steps)==steps[1:]
