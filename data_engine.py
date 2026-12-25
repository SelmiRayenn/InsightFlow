"""Pure data processing shared by API previews and persisted background experiments."""
import csv
import io
import math

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, mean_absolute_error, mean_squared_error
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

MAX_BYTES = 1_000_000


def parse(text):
    if len(text.encode('utf-8')) > MAX_BYTES:
        raise ValueError('Upload a CSV up to 1 MB.')
    rows = list(csv.reader(io.StringIO(text.lstrip('\ufeff')), strict=True))
    if len(rows) < 2 or len(rows) > 5001 or not 1 <= len(rows[0]) <= 50:
        raise ValueError('Use a header and 1–5,000 data rows, with up to 50 columns.')
    headers = rows[0]
    if len(set(headers)) != len(headers) or any(not name.strip() for name in headers):
        raise ValueError('Column names must be nonempty and unique.')
    if any(len(row) != len(headers) for row in rows[1:]):
        raise ValueError('Every row must have the same number of fields as the header.')
    return pd.DataFrame(rows[1:], columns=headers)


def numeric(series):
    stripped = series.str.strip()
    values = pd.to_numeric(stripped.mask(stripped.eq('')), errors='coerce')
    if (values.isna() & stripped.ne('')).any() or not np.isfinite(values.dropna().to_numpy(dtype=float)).all():
        raise ValueError('Column must contain finite numbers and empty cells only.')
    return values.astype(float)


def profile(text):
    frame = parse(text)
    columns, numbers = [], {}
    for name in frame:
        item = {'name': name, 'missing': int(frame[name].str.strip().eq('').sum()),
                'unique': int(frame[name].nunique()), 'type': 'text'}
        try:
            values = numeric(frame[name])
            finite = values.dropna()
            item['type'] = 'numeric'
            if len(finite):
                counts, edges = np.histogram(finite, bins=min(12, max(1, finite.nunique())))
                q1, q3 = finite.quantile([.25, .75])
                spread = q3-q1
                skew = finite.skew() if len(finite) > 2 else float('nan')
                item.update(mean=float(finite.mean()), median=float(finite.median()), minimum=float(finite.min()), maximum=float(finite.max()),
                            skewness=float(skew) if math.isfinite(skew) else None,
                            potential_outliers=int(((finite < q1-1.5*spread) | (finite > q3+1.5*spread)).sum()),
                            histogram=[{'label': f'{edges[i]:.3g}–{edges[i+1]:.3g}', 'count': int(count)} for i, count in enumerate(counts)])
                numbers[name] = values
        except ValueError:
            item['categories'] = [{'label': str(label), 'count': int(count)} for label, count in frame[name].value_counts().head(12).items()]
        columns.append(item)
    correlation = pd.DataFrame(numbers).corr().round(4).astype(object)
    correlation = correlation.where(pd.notnull(correlation), None)
    return {'rows': len(frame), 'columns': columns, 'duplicate_rows': int(frame.duplicated().sum()),
            'preview': frame.head(20).values.tolist(), 'correlations': correlation.to_dict()}


def features_for(frame, columns):
    features = frame[columns].copy()
    for column in features:
        try:
            features[column] = numeric(features[column])
        except ValueError:
            features[column] = features[column].replace('', '(missing)')
    return features


def preprocessor(features):
    numbers = list(features.select_dtypes(include='number').columns)
    categories = [name for name in features if name not in numbers]
    return ColumnTransformer([
        ('numeric', make_pipeline(SimpleImputer(strategy='median', keep_empty_features=True), StandardScaler()), numbers),
        ('categorical', OneHotEncoder(handle_unknown='ignore', max_categories=30, sparse_output=False), categories),
    ])


def validate_columns(frame, target, predictors):
    if target not in frame or not 1 <= len(predictors) <= 10:
        raise ValueError('Select a target and 1–10 predictors.')
    if len(set(predictors)) != len(predictors) or any(name not in frame or name == target for name in predictors):
        raise ValueError('Predictors must be distinct columns other than the target.')


def cleaning_experiment(text, config):
    frame = parse(text)
    target, predictors = config['target'], config['predictors']
    validate_columns(frame, target, predictors)
    y = numeric(frame[target])
    known = np.flatnonzero(y.notna())
    if len(known) < 30 or not y.isna().any():
        raise ValueError('The target needs at least 30 known numeric values and some empty cells.')
    features = features_for(frame, predictors)
    groups = pd.util.hash_pandas_object(frame.iloc[known], index=False).to_numpy()
    if len(set(groups)) < 15:
        raise ValueError('At least 15 distinct known records are required.')
    remaining, test = next(GroupShuffleSplit(n_splits=1, test_size=.2, random_state=42).split(known, groups=groups))
    train, validation = next(GroupShuffleSplit(n_splits=1, test_size=.25, random_state=43).split(remaining, groups=groups[remaining]))
    train, validation, test = known[remaining[train]], known[remaining[validation]], known[test]
    if min(len(train), len(validation), len(test)) < 5:
        raise ValueError('Too few independent observations after grouping.')
    candidates = {'mean': DummyRegressor(strategy='mean'), 'median': DummyRegressor(strategy='median'),
                  'knn': KNeighborsRegressor(n_neighbors=5, weights='distance'),
                  'random_forest': RandomForestRegressor(n_estimators=40, min_samples_leaf=3, random_state=42, n_jobs=1)}
    scores, fitted = [], {}
    for name in config.get('order', candidates):
        estimator = candidates[name]
        pipeline = make_pipeline(preprocessor(features), estimator)
        pipeline.fit(features.iloc[train], y.iloc[train])
        prediction = pipeline.predict(features.iloc[test])
        scores.append({'method': name, 'validation_mae': float(mean_absolute_error(y.iloc[validation], pipeline.predict(features.iloc[validation]))),
                       'test_mae': float(mean_absolute_error(y.iloc[test], prediction)),
                       'test_rmse': float(np.sqrt(mean_squared_error(y.iloc[test], prediction)))})
        fitted[name] = pipeline
    winner = min(scores, key=lambda score: score['validation_mae'])['method']
    model = fitted[winner]
    model.fit(features.iloc[known], y.iloc[known])
    missing = np.flatnonzero(y.isna())
    predictions = model.predict(features.iloc[missing])
    if not np.isfinite(predictions).all():
        raise ValueError('Nonfinite predictions were produced.')
    fills = [{'row': int(row), 'value': float(value)} for row, value in zip(missing, predictions)]
    return {'method': winner, 'target': target, 'scores': scores, 'fills': fills, 'preview': fills[:10],
            'count': len(fills), 'seed': 42, 'split': {'train': len(train), 'validation': len(validation), 'test': len(test)}}


def classify(text, config):
    frame = parse(text)
    target, predictors = config['target'], config['predictors']
    validate_columns(frame, target, predictors)
    if frame[target].str.strip().eq('').any():
        raise ValueError('Fill or remove empty target labels before classification.')
    y = frame[target]
    if not 2 <= y.nunique() <= 20 or y.value_counts().min() < 5:
        raise ValueError('Classification needs 2–20 classes with at least five examples per class.')
    features = features_for(frame, predictors)
    # Group on selected input values so replicated observations stay together.
    groups = pd.util.hash_pandas_object(frame[predictors], index=False).to_numpy()
    for label in y.unique():
        if len(set(groups[y == label])) < 5:
            raise ValueError('Each class needs at least five distinct predictor records.')
    train, test = next(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42).split(features, y, groups))
    if set(y.iloc[train]) != set(y) or set(y.iloc[test]) != set(y):
        raise ValueError('This grouped split does not represent every class. Use more independent records.')
    estimators = {
        'majority_baseline': DummyClassifier(strategy='most_frequent'),
        'logistic_regression': LogisticRegression(max_iter=1500, random_state=42),
        'decision_tree': DecisionTreeClassifier(max_depth=8, min_samples_leaf=3, random_state=42),
        'random_forest': RandomForestClassifier(n_estimators=80, min_samples_leaf=2, random_state=42, n_jobs=1),
    }
    labels = sorted(y.unique().tolist())
    scores = []
    for name, estimator in estimators.items():
        pipeline = make_pipeline(preprocessor(features), estimator)
        pipeline.fit(features.iloc[train], y.iloc[train])
        prediction = pipeline.predict(features.iloc[test])
        scores.append({'method': name, 'accuracy': float(accuracy_score(y.iloc[test], prediction)),
                       'macro_f1': float(f1_score(y.iloc[test], prediction, average='macro', zero_division=0)),
                       'confusion_matrix': confusion_matrix(y.iloc[test], prediction, labels=labels).tolist(),
                       'parameters': {key: value for key, value in estimator.get_params().items() if isinstance(value, (str, int, float, bool, type(None)))}})
    return {'scores': scores, 'labels': labels, 'train_rows': len(train), 'test_rows': len(test), 'seed': 42,
            'target': target, 'predictors': predictors,
            'limitation': 'One grouped holdout comparison. Tuning from these scores requires a new untouched final evaluation. Results do not establish production performance.'}


def manual_clean(text, operation, column=None):
    frame = parse(text)
    before = len(frame)
    if operation == 'remove_duplicates':
        frame = frame.drop_duplicates()
    elif operation == 'trim_text':
        if column not in frame:
            raise ValueError('Choose a column.')
        frame[column] = frame[column].str.strip()
    elif operation in ('mean', 'median', 'mode', 'drop_missing'):
        if column not in frame:
            raise ValueError('Choose a column.')
        missing = frame[column].str.strip().eq('')
        if operation == 'drop_missing':
            frame = frame.loc[~missing]
        elif operation == 'mode':
            modes = frame.loc[~missing, column].mode()
            if modes.empty:
                raise ValueError('There are no observed values to use.')
            frame.loc[missing, column] = modes.iloc[0]
        else:
            values = numeric(frame[column])
            replacement = getattr(values, operation)()
            if not math.isfinite(replacement):
                raise ValueError('There are no observed numeric values.')
            frame.loc[missing, column] = str(float(replacement))
    else:
        raise ValueError('Unknown cleaning operation.')
    return {'csv_text': frame.to_csv(index=False), 'rows_before': before, 'rows_after': len(frame), 'preview': frame.head(10).values.tolist()}


def apply_fills(text, result):
    frame = parse(text)
    for fill in result['fills']:
        row, column = fill['row'], result['target']
        if frame.at[row, column].strip():
            raise ValueError('The saved target cell is no longer empty.')
        frame.at[row, column] = str(fill['value'])
    return frame.to_csv(index=False)
