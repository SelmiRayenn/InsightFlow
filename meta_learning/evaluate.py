"""Source-grouped evaluation; selection uses validation errors, never test errors."""
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from .ranker import ROOT, METHODS

DATA = ROOT/'sample-data'/'benchmark'
FIELDS = ['missing','skew','kurt','correlation','distinct','width']
OLD = {'concrete_strength','wine_quality','energy_efficiency'}


def fit(data):
    x = data[FIELDS].to_numpy()
    y = data[METHODS].to_numpy()
    scaler = StandardScaler().fit(x)
    model = Ridge(alpha=10).fit(scaler.transform(x),y)
    return dict(mean=scaler.mean_.tolist(),scale=scaler.scale_.tolist(),
                weights=model.coef_.tolist(),intercept=model.intercept_.tolist(),
                trials=len(data),sources=int(data.source.nunique()),version='public-v2')


def evaluate(model, sample):
    x = sample[FIELDS].to_numpy()
    estimated = ((x-model['mean'])/model['scale']) @ np.array(model['weights']).T + model['intercept']
    choice = estimated.argmin(1)
    actual = sample[METHODS].to_numpy()
    test = sample[['test_'+m for m in METHODS]].to_numpy()
    rows = np.arange(len(sample))
    return pd.DataFrame(dict(source=sample.source.to_numpy(),
        hit=np.isclose(actual[rows,choice],actual.min(1),rtol=1e-9,atol=1e-12),
        regret=actual[rows,choice]-actual.min(1),test_error=test[rows,choice]))


def metrics(rows):
    return rows.groupby('source')[['hit','regret','test_error']].mean().mean().to_dict()


def train():
    data = pd.read_csv(DATA/'trials.csv')
    manifest = json.loads((DATA/'manifest.json').read_text())
    if set(data.source)!=set(manifest) or not np.isfinite(data[FIELDS+METHODS]).all().all():
        raise ValueError('Incomplete benchmark')
    baseline = json.loads((ROOT/'meta_learning'/'baseline.json').read_text())
    folds = []
    for source in sorted(manifest):
        train = data[data.source!=source]
        folds.append(evaluate(fit(train),data[data.source==source]))
    results = pd.concat(folds)
    fresh = data[~data.source.isin(OLD)]
    previous = evaluate(baseline,fresh)
    candidate = results[~results.source.isin(OLD)]
    summary = dict(scenarios=len(data),sources=len(manifest),evaluations=len(data)*4,
                   new_sources=fresh.source.nunique(),old_on_new=metrics(previous),
                   candidate_on_new=metrics(candidate),candidate_all=metrics(results))
    previous_file = DATA/'candidate-15.json'
    if previous_file.exists():
        extra = {name for name,meta in manifest.items() if '/Rdatasets/' in meta['source']}
        if extra:
            sample = data[data.source.isin(extra)]
            summary['expansion'] = dict(
                sources=len(extra),scenarios=len(sample),
                original=metrics(evaluate(baseline,sample)),
                prior_candidate=metrics(evaluate(json.loads(previous_file.read_text()),sample)),
                expanded=metrics(results[results.source.isin(extra)]))
    # Publish only if the new model reduces selection regret and held-out error.
    good = all(summary['candidate_on_new'][m] <= summary['old_on_new'][m] for m in ['regret','test_error'])
    summary['promoted'] = bool(good)
    model = fit(data)
    (DATA/'candidate.json').write_text(json.dumps(model,indent=2))
    results.groupby('source').mean().to_csv(DATA/'evaluation-by-source.csv')
    (DATA/'evaluation.json').write_text(json.dumps(summary,indent=2))
    (ROOT/'ranker.json').write_text(json.dumps(model if good else baseline,indent=2))
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    train()
