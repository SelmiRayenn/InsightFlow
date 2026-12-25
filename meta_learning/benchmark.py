"""Generate replayable public imputation experiments, never using app uploads."""
import json
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import io
import httpx
import numpy as np
import pandas as pd
from sklearn import datasets
from data_science.engine import cleaning_experiment
from meta_learning.ranker import features, METHODS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'sample-data' / 'benchmark'
SOURCES = DATA / 'sources'
FIELDS = ['missing','skew','kurt','correlation','distinct','width']


def collect():
    SOURCES.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((DATA/'manifest.json').read_text()) if (DATA/'manifest.json').exists() else {}
    def save(name, frame, url):
        frame = frame.select_dtypes(include='number').dropna().drop_duplicates()
        frame = frame.loc[:,frame.nunique()>1].iloc[:,:11]
        if len(frame)<75 or frame.shape[1]<2:
            return
        frame = frame.sample(min(450,len(frame)), random_state=82).reset_index(drop=True)
        path = SOURCES / (name+'.csv')
        frame.to_csv(path,index=False,lineterminator='\n')
        manifest[name] = dict(rows=len(frame),columns=list(frame.columns),source=url,
                              sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    for name in ['iris','wine','diabetes','digits']:
        frame = getattr(datasets,'load_'+name)(as_frame=True).data
        save(name,frame,'https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_'+name+'.html')
    prior = ROOT.parent/'InsightFlow-Django-Original-Style'/'cleaning-research'/'data'
    if (prior/'manifest.json').exists():
        for info in json.loads((prior/'manifest.json').read_text()):
            name = info['name']
            frame = pd.read_csv(prior/(name+'.csv'))
            save(name,frame.iloc[:,:-2 if name!='concrete_strength' else -1],info['source'])
    def fetch(name):
        url = 'https://raw.githubusercontent.com/mwaskom/seaborn-data/master/'+name+'.csv'
        try:
            response = httpx.get(url,timeout=15)
            response.raise_for_status()
            save(name,pd.read_csv(io.BytesIO(response.content)),url)
        except (httpx.HTTPError,ValueError) as exc:
            print(name,type(exc).__name__)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch,['penguins','mpg','diamonds','tips','car_crashes','planets','geyser','taxis','seaice','dots']))
    (DATA/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True))
    print('Sources',sorted(manifest),flush=True)


def run_source(item):
    name,meta=item
    records=[]
    path = SOURCES/(name+'.csv')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=meta['sha256']:
        raise ValueError('Snapshot changed: '+name)
    frame = pd.read_csv(path)
    targets = [c for c in frame if frame[c].nunique()>=8][:5]
    for target in targets:
        for seed in [17,37]:
            for rate in [.1,.25]:
                for mechanism in ['random','predictor']:
                    x = frame.copy()
                    inputs = [c for c in frame if c!=target]
                    rng = np.random.default_rng(seed)
                    weight = None
                    if mechanism=='predictor':
                        weight = .05+x[inputs[0]].rank(pct=True).to_numpy()**3
                        weight /= weight.sum()
                    idx = rng.choice(len(x),round(rate*len(x)),replace=False,p=weight)
                    x[target] = x[target].astype(float)
                    x.loc[idx,target] = np.nan
                    try:
                        result = cleaning_experiment(x.to_csv(index=False),dict(target=target,predictors=inputs))
                    except ValueError:
                        continue
                    scale = x[target].std()
                    if not np.isfinite(scale) or scale<=0:
                        continue
                    values = features(x,target,len(idx)/len(x))
                    row = dict(source=name,column=target,seed=seed,mechanism=mechanism,**dict(zip(FIELDS,values)))
                    for score in result['scores']:
                        row[score['method']] = score['validation_mae']/scale
                        row['test_'+score['method']] = score['test_mae']/scale
                    row['masked_mae'] = np.mean([abs(frame.at[f['row'],target]-f['value']) for f in result['fills']])/scale
                    records.append(row)
    if not records:
        raise ValueError('No usable trials for '+name)
    return records


def generate():
    manifest = json.loads((DATA/'manifest.json').read_text())
    rows = [row for item in manifest.items() for row in run_source(item)]
    pd.DataFrame(rows).to_csv(DATA/'trials.csv',index=False)


if __name__=='__main__':
    import sys
    if '--collect' in sys.argv:
        collect()
    generate()
