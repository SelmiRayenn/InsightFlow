"""Verify the frozen corpus, answer key and archive before delivery."""
import csv
import hashlib
import json
import zipfile
import importlib.metadata as metadata
from pathlib import Path
from .examples import DATA

ROOT = DATA.parents[1]


def package():
    manifest = json.loads((DATA/'manifest.json').read_text())
    report = json.loads((DATA/'evaluation.json').read_text())
    with (DATA/'trials.csv').open() as f:
        trials = list(csv.DictReader(f))
    assert len(trials)==report['scenarios']
    assert {row['source'] for row in trials}==set(manifest)
    assert len({tuple(r[k] for k in ('source','column','seed','mechanism','missing')) for r in trials})==len(trials)
    with (DATA/'demo-key.csv').open() as f:
        key = list(csv.reader(f))[1:]
    expected = []
    for name,meta in sorted(manifest.items()):
        path = DATA/'sources'/(name+'.csv')
        assert hashlib.sha256(path.read_bytes()).hexdigest()==meta['sha256']
        file = name+'-missing.csv'
        with path.open() as original, (DATA/'demo'/file).open() as example:
            header,*rows = csv.reader(original)
            fields,*test = csv.reader(example)
        assert header==fields and len(rows)==len(test)==meta['rows']
        for i,(a,b) in enumerate(zip(rows,test),2):
            assert len(a)==len(b)
            for field,x,y in zip(fields,a,b):
                if x!=y:
                    assert y==''
                    expected.append([file,str(i),field,x])
    assert expected==key
    dest = ROOT.parent/'InsightFlow-training-data.zip'
    files = [*DATA.rglob('*.csv'),*DATA.glob('*.json'),DATA/'README.md',ROOT/'ranker.json',
             ROOT/'meta_learning/baseline.json',ROOT/'sample-data/meta-training.csv',ROOT/'data_science/engine.py',
             *[ROOT/f'meta_learning/{name}.py' for name in ['evaluate','benchmark','ranker','expand','examples']]]
    with zipfile.ZipFile(dest.with_suffix('.tmp'),'w',zipfile.ZIP_DEFLATED) as out:
        for file in files:
            out.write(file,file.relative_to(ROOT).as_posix())
        out.write(DATA/'README.md','README.md')
        out.writestr('requirements.txt',''.join(f'{x}=={metadata.version(x)}\n' for x in ['pandas','numpy','httpx','scikit-learn']))
    with zipfile.ZipFile(dest.with_suffix('.tmp')) as zipped:
        assert zipped.testzip() is None
    dest.with_suffix('.tmp').replace(dest)
    print(len(manifest),'sources',sum(x['rows'] for x in manifest.values()),'rows',len(key),'hidden cells',len(trials),'trials',dest)


if __name__=='__main__':
    package()
