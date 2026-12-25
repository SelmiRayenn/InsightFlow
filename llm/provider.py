import os, json, httpx
async def interpret(goal, columns):
    """Constrain model output to existing column names and advisory settings."""
    token = os.getenv('INSIGHTFLOW_LOCAL_TOKEN')
    url, key, model = (os.getenv(k) for k in ('LLM_API_URL','LLM_API_KEY','LLM_MODEL'))
    if token:
        url,key,model=('http://model:8080/v1/chat/completions' if os.getenv('INSIGHTFLOW_CONTAINER') == '1' else 'http://127.0.0.1:18084/v1/chat/completions'),token,'insightflow'
    if not (url and key and model):
        return {}
    messages = [
        {'role':'system','content':'Interpret a cleaning request. Return only JSON with target (explicit classification target or null), exclude (array of columns explicitly protected), and only (array of columns explicitly requested for cleaning, empty for general cleaning). Never guess names. Example: {"target":null,"exclude":[],"only":[]}.'},
        {'role':'user','content':json.dumps(dict(goal=goal,columns=columns))}]
    try:
        async with httpx.AsyncClient(timeout=20,trust_env=not bool(token)) as client:
            response=await client.post(url,headers={'Authorization':'Bearer '+key},json={
                'model':model,'messages':messages,'max_tokens':180,'temperature':0,
                'response_format':{'type':'json_object'}})
        response.raise_for_status()
        data=json.loads(response.json()['choices'][0]['message']['content'])
        allowed=[c for c in columns if c.casefold() in goal.casefold()]
        if not isinstance(data,dict) or not all(isinstance(data.get(k),list) for k in ('exclude','only')):
            return {}
        return dict(target=data.get('target') if data.get('target') in allowed else None,
                    exclude=[c for c in allowed if c in data['exclude']],
                    only=[c for c in allowed if c in data['only'] and c!=data.get('target')])
    except (httpx.HTTPError,ValueError,TypeError,KeyError,IndexError):
        return {}
