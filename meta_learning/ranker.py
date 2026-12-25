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


def rank(frame, target, model=None):
    model = model or json.loads((ROOT/'ranker.json').read_text())
    x = np.array(features(frame,target,float(frame[target].str.strip().eq('').mean())))
    errors = np.array(model['intercept']) + np.array(model['weights']) @ ((x-model['mean'])/model['scale'])
    return [METHODS[i] for i in np.argsort(errors)]


if __name__ == '__main__':
    from .evaluate import train
    train()
