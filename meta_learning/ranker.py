"""Predict relative imputation errors from the team's public-data trials."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
METHODS = ['mean','median','knn','random_forest']


def features(frame, target, missing):
    numeric = frame.apply(pd.to_numeric, errors='coerce')
    y = numeric.pop(target)
    correlation = numeric.corrwith(y).abs().max()
    return np.nan_to_num([missing, abs(y.skew()), abs(y.kurt()), correlation,
                          y.nunique()/max(1,y.count()), len(numeric.columns)]).tolist()


def rank(frame, target):
    model = json.loads((ROOT/'ranker.json').read_text())
    x = np.array(features(frame,target,float(frame[target].str.strip().eq('').mean())))
    errors = np.array(model['intercept']) + np.array(model['weights']) @ ((x-model['mean'])/model['scale'])
    return [METHODS[i] for i in np.argsort(errors)]


def train(research=None):
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler
    from sklearn.model_selection import LeaveOneGroupOut
    path = ROOT/'sample-data'/'meta-training.csv'
    if research:
        data = pd.read_csv(research/'results'/'experiments.csv')
        rows = []
        for name, trials in data.groupby('dataset'):
            frame = pd.read_csv(research/'data'/f'{name}.csv')[trials.column.unique()]
            for (column,rate,seed), group in trials.groupby(['column','missing_rate','seed']):
                scores = group.set_index('method').loc[METHODS]
                rows.append([name,column,seed,*features(frame,column,rate),*(scores.validation_mae/scores.train_scale)])
        pd.DataFrame(rows, columns=['source','column','seed','missing','skew','kurt','correlation','distinct','width',*METHODS]).to_csv(path,index=False)
    data = pd.read_csv(path)
    x,y = data.iloc[:,3:9].values, data[METHODS].values
    def fit(indices):
        scaler = StandardScaler().fit(x[indices])
        return scaler, Ridge(alpha=10).fit(scaler.transform(x[indices]),y[indices])
    hits = []
    for tr,te in LeaveOneGroupOut().split(x,y,data.source):
        scale, model = fit(tr)
        hits.extend(model.predict(scale.transform(x[te])).argmin(1)==y[te].argmin(1))
    scale, model = fit(slice(None))
    info = dict(mean=scale.mean_.tolist(),scale=scale.scale_.tolist(),weights=model.coef_.tolist(),
                intercept=model.intercept_.tolist(),trials=len(data),sources=int(data.source.nunique()),
                held_out_source_top1=float(np.mean(hits)))
    (ROOT/'ranker.json').write_text(json.dumps(info,indent=2))
    print(len(data), data.source.unique(), np.mean(hits))


if __name__ == '__main__':
    import sys
    train(Path(sys.argv[1]) if len(sys.argv)>1 else None)
