"""Offline domain-label pilot. No output is used by the production ranker."""
import hashlib
import json
import re
from difflib import SequenceMatcher
from collections import Counter
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_score, recall_score, f1_score, confusion_matrix
from sklearn.model_selection import GroupKFold
from sklearn.feature_extraction import DictVectorizer
from .domains import ROOT, OUT


def tokens(text):
    text = re.sub('([a-z])([A-Z])',r'\1 \2',text)
    return re.findall('[a-z]+|[0-9]+',text.lower())


def features(row):
    words = [w for w in tokens(row.research_objective) if w not in
             'how does do the a an and vary with across between by from compare in over of'.split()]
    names = tokens(row.column)
    matches = [max((SequenceMatcher(None,n,w).ratio() for w in words),default=0) for n in names]
    return {'overlap':len(set(names)&set(words))/len(set(names)),
            'similarity':max(matches),'average':np.mean(matches),
            'prefix':float(any(min(len(n),len(w))>=3 and (n.startswith(w) or w.startswith(n))
                               for n in names for w in words)),
            'name_length':min(len(row.column),25)/25,
            'domain':row.domain,'kind':row.observed_type,
            'correlation':row.strongest_absolute_r if pd.notna(row.strongest_absolute_r) else 0.,
            'unknown':float(pd.isna(row.strongest_absolute_r))}


def audit():
    data = pd.read_csv(OUT/'annotations.csv',keep_default_na=False)
    data['strongest_absolute_r'] = pd.to_numeric(data.strongest_absolute_r.replace('',np.nan))
    manifest = json.loads((OUT/'manifest.json').read_text())
    assert set(data.source)==set(manifest)
    assert not data.duplicated(['objective_id','column']).any()
    assert data.importance.isin(range(1,6)).all()
    assert ((data.importance==5)==(data.must_keep=='yes')).all()
    assert data.annotation_status.eq('provisional').all()
    assert data.groupby('objective_id').source.nunique().max()==1
    data['pair_r']=np.nan
    total=0
    for src,meta in manifest.items():
        path=ROOT/meta['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==meta['sha256']
        frame=pd.read_csv(path)
        total+=len(frame)
        assert list(frame.columns)==meta['columns'] and len(frame)==meta['rows']
        sub=data[data.source==src]
        assert sub.domain.eq(meta['domain']).all() and sub.research_objective.nunique()==2
        assert sub.objective_id.nunique()==2
        for _,g in sub.groupby('objective_id'):
            assert set(g.column)==set(frame.columns) and g.research_objective.nunique()==1
            assert sorted(g.loc[g.importance==5,'role'])==['focal variable','outcome']
            assert g.loc[g.role=='outcome','allow_as_predictor'].item()=='no'
            # Use ground-truth roles solely to identify the weak-pair evaluation subset.
            a,b=g.loc[g.importance==5,'column']
            pair=frame[[a,b]].apply(pd.to_numeric,errors='coerce').dropna()
            if len(pair)>=30 and pair.nunique().min()>1:
                data.loc[g.index,'pair_r']=pair[a].corr(pair[b])
    return data,total


def test_integrity():
    audit()


def evaluate():
    data,total=audit()
    y=data.importance.to_numpy()
    x=[features(r) for r in data.itertuples()]
    probes=[]
    for fold,(train,test) in enumerate(GroupKFold(5).split(x,y,data.source),1):
        assert not set(data.source.iloc[train]) & set(data.source.iloc[test])
        data.loc[test,'fold']=fold
        for mode in ['correlation_only','context']:
            feats=x if mode=='context' else [{k:f[k] for k in ('correlation','unknown')} for f in x]
            vec=DictVectorizer()
            a=vec.fit_transform([feats[i] for i in train])
            b=vec.transform([feats[i] for i in test])
            model=LogisticRegression(max_iter=1000,class_weight='balanced').fit(a,y[train]==5)
            data.loc[test,mode]=model.predict(b).astype(int)
            if mode=='context':
                for i in test:
                    r=data.iloc[i].copy()
                    if r.column.lower()!='income' or r.importance!=5:
                        continue
                    for term in ['income','earnings','household resources']:
                        r.research_objective=re.sub(r'\bincome\b',term,data.iloc[i].research_objective,flags=re.I)
                        prediction=model.predict(vec.transform([features(r)]))[0]
                        probes.append([r.source,term,r.research_objective,int(prediction)])
                rating=LogisticRegression(max_iter=1000).fit(a,y[train])
                data.loc[test,'predicted_rating']=rating.predict(b)
    for c in ['fold','predicted_rating','context','correlation_only']:
        data[c]=data[c].astype(int)
    result=dict(sources=int(data.source.nunique()),rows=total,ratings=len(data),questions=int(data.objective_id.nunique()),
                rating_distribution=dict(Counter(map(str,y))),exact_rating=float((y==data.predicted_rating).mean()),
                rating_macro_f1=f1_score(y,data.predicted_rating,average='macro'),
                confusion_matrix_1_to_5=confusion_matrix(y,data.predicted_rating,labels=[1,2,3,4,5]).tolist())
    critical=y==5
    focal=data.role.eq('focal variable')
    weak=focal & (data.pair_r.abs()<.2)
    result['numeric_pairs']=int((focal & data.pair_r.notna()).sum())
    for mode in ['correlation_only','context']:
        pred=data[mode].astype(bool)
        result[mode]=dict(precision=precision_score(critical,pred),recall=recall_score(critical,pred),
            f1=f1_score(critical,pred),critical_recovered=int(pred[critical].sum()),critical_count=int(critical.sum()),
            false_positives=int(pred[~critical].sum()),weak_focal_recovered=int(pred[weak].sum()),
            weak_focal_count=int(weak.sum()),both_critical_recovered=int(pred[critical].groupby(data.objective_id).all().sum()))
    probe=pd.DataFrame(probes,columns=['source','wording','question','flagged_critical'])
    probe.to_csv(OUT/'pilot-wording.csv',index=False)
    result['income_wording']=probe.groupby('wording').flagged_critical.agg(['sum','count']).to_dict('index')
    columns=['source','domain','fold','objective_id','research_objective','column','importance','role','pair_r',
             'predicted_rating','context','correlation_only']
    data[columns].to_csv(OUT/'pilot-predictions.csv',index=False)
    (OUT/'pilot-results.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
    print(data.loc[data.column.str.lower()=='income',['objective_id','importance','predicted_rating','context','pair_r']].to_string(index=False))


if __name__=='__main__':
    evaluate()
