import base64
import csv
import io
import os
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

import backend.supabase_accounts as api
from backend.worker import process_one


@pytest.fixture
def workspace(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', os.environ['INSIGHTFLOW_TEST_DATABASE_URL'])
    people = {}
    with api.connect() as db:
        db.execute('CREATE SCHEMA IF NOT EXISTS auth; CREATE TABLE IF NOT EXISTS auth.users(id uuid PRIMARY KEY)')
        for name in ['supabase_auth.sql', 'projects.sql', 'workbench.sql']:
            db.execute((Path(__file__).parents[1] / 'database' / name).read_text())
        for label in ['owner', 'reviewer', 'scientist', 'stranger']:
            uid = str(uuid4())
            people[label] = {'id': uid, 'email': f'{uid}@example.test', 'role': 'data_scientist'}
            db.execute('INSERT INTO auth.users VALUES (%s)', (uid,))
            db.execute('INSERT INTO insightflow.auth_profiles(id,email) VALUES (%s,%s)', (uid, people[label]['email']))
    def identity(request: Request):
        return people[request.headers.get('X-Test-User', 'owner')]
    api.app.dependency_overrides[api.signed_in] = identity
    with TestClient(api.app, headers={'X-InsightFlow': '1'}) as client:
        pid = client.post('/api/projects', json={'name': 'Workbench test'}).json()['id']
        with api.connect() as db:
            for label, role in [('reviewer', 'reviewer'), ('scientist', 'data_scientist')]:
                db.execute('INSERT INTO insightflow.project_members(project_id,profile_id,role) VALUES (%s,%s,%s)', (pid, people[label]['id'], role))
        yield client, pid
    api.app.dependency_overrides.clear()
    with api.connect() as db:
        db.execute('DELETE FROM insightflow.projects WHERE id=%s', (pid,))
        for person in people.values():
            db.execute('DELETE FROM auth.users WHERE id=%s', (person['id'],))


def upload(client, pid):
    text = 'record,measurement,input,label\n' + ''.join(f'{i},{"" if i%11==0 else i*2},{i},{"A" if i%2 else "B"}\n' for i in range(100))
    body = {'name': 'demo.csv', 'csv_text': text, 'request_id': str(uuid4())}
    response = client.post(f'/api/projects/{pid}/data', json=body)
    assert response.status_code == 201, response.text
    repeat = client.post(f'/api/projects/{pid}/data', json=body)
    assert repeat.json()['id'] == response.json()['id']
    return response.json()['id'], text


def test_chat_provider_and_invalid_responses(workspace, monkeypatch):
    import httpx
    client, pid = workspace
    did, _ = upload(client, pid)
    url = f'/api/projects/{pid}/data/{did}/assistant'
    monkeypatch.setenv('INSIGHTFLOW_LOCAL_TOKEN', 'temporary-test-token')
    replies = iter([(200, {'choices':[{'message':{'content':'Compare the two inputs.'}}]}),
                    (200, {'choices':[]}), (401, {'error':'denied'})])

    def reply(self, endpoint, **kwargs):
        assert endpoint.startswith('http://127.0.0.1:18084/')
        content = kwargs['json']['messages'][-1]['content']
        assert 'correlations' in content and 'preview' not in content and 'csv_text' not in content
        status, body = next(replies)
        return httpx.Response(status, json=body, request=httpx.Request('POST', endpoint))

    monkeypatch.setattr(httpx.Client, 'post', reply)
    def ask():
        return client.request('POST', url, json={'question':'What is correlated?'}).json()
    assert ask()['mode'] == 'llm'
    assert ask()['mode'] == 'local'
    assert 'access denied' in ask()['notice']


def test_full_cleaning_review_report_flow(workspace):
    client, pid = workspace
    did, original = upload(client, pid)
    url = f'/api/projects/{pid}/data/{did}'
    assert client.get(url).json()['profile']['rows'] == 100
    response = client.post(url+'/experiments', json={'kind': 'cleaning', 'target': 'measurement', 'predictors': ['input']})
    assert response.status_code == 202
    eid = response.json()['id']
    assert process_one()
    result = client.get(url+f'/experiments/{eid}').json()
    assert result['status'] == 'ready', result
    assert len(result['result']['scores']) == 4
    assert 'fills' not in result['result']
    output = client.post(url+f'/experiments/{eid}/apply').json()['id']
    assert client.post(url+f'/experiments/{eid}/apply').json()['id'] == output
    assert client.get(url+'/download').json()['csv_text'] == original
    output_url = f'/api/projects/{pid}/data/{output}'
    clean = list(csv.reader(io.StringIO(client.get(output_url+'/download').json()['csv_text'])))
    before = list(csv.reader(io.StringIO(original)))
    for index, row in enumerate(before[1:], 1):
        assert clean[index][0] == row[0]
        assert clean[index][2:] == row[2:]
        assert clean[index][1]
        if row[1]:
            assert clean[index][1] == row[1]
    client.headers['X-Test-User'] = 'reviewer'
    assert client.post(output_url+'/reviews', json={'decision': 'approved', 'message': 'Reviewed'}).status_code == 200
    assert client.post(url+'/experiments', json={'target':'measurement','predictors':['input']}).status_code == 403
    assert client.post(url+f'/experiments/{eid}/apply').status_code == 403
    pdf = client.get(output_url+'/report')
    assert pdf.status_code == 200, pdf.text
    assert base64.b64decode(pdf.json()['base64']).startswith(b'%PDF')
    client.headers['X-Test-User'] = 'stranger'
    for suffix in ['', '/download', '/report', '/rows', f'/experiments/{eid}']:
        assert client.get(url+suffix).status_code == 404


def test_models_filters_manual_versions_and_assistant(workspace, monkeypatch):
    client, pid = workspace
    did, text = upload(client, pid)
    url = f'/api/projects/{pid}/data/{did}'
    transform = {'operation':'median','column':'measurement','apply':False,'request_id':str(uuid4())}
    assert client.post(url+'/transform', json=transform).json()['rows_after'] == 100
    assert len(client.get(f'/api/projects/{pid}/data').json()) == 1
    transform['apply'] = True
    output = client.post(url+'/transform', json=transform).json()['id']
    assert client.post(url+'/transform', json=transform).json()['id'] == output
    assert client.get(url+'/rows?column=label&contains=A').json()['total'] == 50
    response = client.post(url+'/experiments', json={'kind':'classification','target':'label','predictors':['input','measurement']})
    eid = response.json()['id']
    assert process_one()
    result = client.get(url+f'/experiments/{eid}').json()
    assert result['status'] == 'ready', result
    assert len(result['result']['scores']) == 4
    for score in result['result']['scores']:
        assert 0 <= score['macro_f1'] <= 1
        assert sum(map(sum, score['confusion_matrix'])) == result['result']['test_rows']
    monkeypatch.delenv('LLM_API_KEY', raising=False)
    assistant = client.post(url+'/assistant', json={'question':'Explain model accuracy'}).json()
    assert assistant['mode'] == 'local'
    assert 'Recorded experiment scores' in assistant['answer']
    client.headers['X-Test-User'] = 'scientist'
    assert client.post(url+'/reviews', json={'decision':'approved','message':'Review'}).status_code == 403
    assert client.post(url+'/reviews', json={'decision':'comment','message':'My feedback'}).status_code == 200
    assert client.get(f'/api/projects/{pid}/data/audit').json()


def test_invalid_csv_and_leakage_inputs(workspace):
    client, pid = workspace
    base = f'/api/projects/{pid}/data'
    for text in ['a,a\n1,2\n', 'a,b\n1\n', 'a\n"broken']:
        assert client.post(base, json={'name':'bad.csv','csv_text':text,'request_id':str(uuid4())}).status_code == 422
    did, _ = upload(client,pid)
    assert client.post(base+f'/{did}/experiments', json={'target':'measurement','predictors':['measurement']}).status_code == 422

def test_agent_approval_and_public_tools(workspace):
    from agent.orchestrator import process_plan
    client,pid = workspace
    base = f'/api/projects/{pid}/data'
    assert client.post(base+'/public/iris/import').status_code == 200
    did, original = upload(client,pid)
    path = base+'/'+did
    goal = {'goal':'Prepare the dataset and predict label'}
    response = client.post(path+'/agent',json=goal)
    assert response.status_code == 202
    rid = response.json()['id']
    assert process_plan()
    run = client.get(path+'/agent').json()['run']
    assert run['status']=='review'
    step = run['plan']['steps'][0]
    assert len(step['ranking'])==4 and 'fills' not in step
    assert run['plan']['model']['predictors']==['input']
    decision = dict(choices=['experiment'],train=True)
    url = path+'/agent/'+rid
    client.headers['X-Test-User']='reviewer'
    assert client.post(url,json=decision).status_code==403
    assert client.get(path+'/agent').json()['run'] is None
    client.headers['X-Test-User']='owner'
    assert client.post(url,json=dict(choices=['drop_missing'])).status_code==422
    output = client.post(url,json=decision).json()['id']
    assert output!=did and client.post(url,json=decision).json()['id']==output
    assert client.get(path+'/download').json()['csv_text']==original
    assert process_one()
    version = client.get(base+'/'+output).json()
    assert version['profile']['columns'][1]['missing']==0
    assert version['experiments'][0]['status']=='ready'

def test_learning_and_private_history(workspace):
    from agent.orchestrator import process_plan
    client,pid=workspace
    did,_=upload(client,pid)
    base=f'/api/projects/{pid}/data'
    path=base+'/'+did
    prefs=base+'/preferences/me'

    def ask():
        response=client.post(path+'/assistant',json={'question':'Clean this dataset'})
        assert response.json()['mode']=='plan'
        assert process_plan()
        return client.get(path+'/agent').json()['run']

    for _ in range(2):
        run=ask()
        assert run['plan']['steps'][0]['default']=='experiment'
        url=path+'/agent/'+run['id']
        decision={'choices':['median']}
        assert client.post(url,json=decision).is_success
        assert client.post(url,json=decision).is_success
    assert list(client.get(prefs).json()['counts'].values())==[{'median':2}]
    run=ask()
    assert run['plan']['steps'][0]['default']=='median'
    assert len(client.get(path+'/thread').json())==3
    client.headers['X-Test-User']='scientist'
    assert client.get(path+'/thread').json()==[]
    assert client.get(prefs).json()['counts']=={}
    client.headers['X-Test-User']='owner'
    assert client.put(prefs+'?enabled=false&reset=true').json()=={'enabled':False,'counts':{}}
    client.post(path+'/agent/'+run['id'],json={'reject':True,'choices':[]})
    assert client.get(prefs).json()['counts']=={}
    assert client.delete(path+'/thread').is_success
    assert not client.get(path+'/thread').json()


def test_scientific_learning(workspace):
    from agent.orchestrator import process_plan
    client,pid=workspace
    base=f'/api/projects/{pid}/data'
    route=base+'/learning/me'
    did,text=upload(client,pid)
    assert not client.get(route).json()['enabled']
    assert client.put(route+'?enabled=true').json()['enabled']
    path=base+'/'+did
    assert client.post(path+'/agent',json={'goal':'Prepare this dataset and predict label'}).is_success
    assert process_plan()
    assert client.get(route).json()['metrics']['trials']==1
    for i in range(3):
        if i:
            csv='record,measurement,input,label\n'+''.join(f'{j},{"" if j%11==0 else j*(2+i)},{j},"A"\n' for j in range(100))
            did=client.post(base,json={'name':'test.csv','csv_text':csv,'request_id':str(uuid4())}).json()['id']
        response=client.post(base+'/'+did+'/experiments',json={'kind':'cleaning','target':'measurement','predictors':['input']})
        assert response.is_success
        assert process_one()
        assert client.get(route).json()['metrics']['trials']==i+1
    metrics=client.get(route).json()['metrics']
    assert metrics['sources']==3 and 'candidate_regret' in metrics and 'model' not in metrics
    assert client.get(route,headers={'X-Test-User':'scientist'}).json()['metrics']=={}
    assert client.put(route+'?enabled=true',headers={'X-Test-User':'reviewer'}).status_code==403
    assert client.put(route+'?enabled=false&reset=true').json()['metrics']=={}


def test_update_requires_better_grouped_choices():
    from meta_learning.online import public,evaluate
    model=public()
    model['intercept']=[0.1,0,0,0]
    rows=[dict(family=str(i),x=model['mean'],y=[0,1,1,1]) for i in range(3)]
    assert not evaluate(rows[:2],model)['promoted']
    assert evaluate(rows,model)['promoted']
    assert not evaluate([dict(r,y=[1,1,1,1]) for r in rows],model)['promoted']


def test_domain_context_and_critic_are_in_plan(workspace):
    from agent.domain import context
    from agent.critic import review
    client,pid=workspace
    did,_=upload(client,pid)
    path=f'/api/projects/{pid}/data/{did}'
    assert context('study income inequality', ['Income','Sales'])['protected_columns']
    result=review({'columns':[{'name':'customer_id','identifier':True}]}, {},
                  [{'operation':'experiment','column':'value','predictors':['customer_id']}], {})
    assert result['status']=='blocked'
