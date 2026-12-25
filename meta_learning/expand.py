"""Extend the saved experiment corpus with additional numeric Rdatasets snapshots."""
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import hashlib
import json
import io
import httpx
import pandas as pd
from .benchmark import DATA, run_source

COLLECTION = """AER/CASchools AER/Electricity1955 AER/HousePrices AER/Journals AER/RecreationDemand
carData/Prestige carData/Salaries DAAG/frogs DAAG/possum datasets/airquality datasets/quakes
datasets/Seatbelts Ecdat/Computers ggplot2/economics ggplot2/seals ISLR/Carseats ISLR/College
ISLR/Hitters MASS/cpus MASS/crabs MASS/fgl MASS/gilgais modeldata/biomass openintro/cars04
openintro/exam_grades""".split()


def expand():
    manifest = json.loads((DATA/'manifest.json').read_text())
    new = {}
    for item in COLLECTION:
        name = item.split('/')[1]
        key = name.lower()
        if key in manifest:
            continue
        url = 'https://vincentarelbundock.github.io/Rdatasets/csv/'+item+'.csv'
        cache = Path('.private/extra')/(name+'.csv')
        raw = cache.read_bytes() if cache.exists() else httpx.get(url,timeout=30).raise_for_status().content
        frame = pd.read_csv(io.BytesIO(raw)).drop(columns=['rownames','district','case','index','census','sample','course_grade','estperf'],errors='ignore')
        frame = frame.select_dtypes(include='number').iloc[:,:11].dropna().drop_duplicates()
        frame = frame.loc[:,frame.nunique()>1]
        if len(frame)<75 or frame.shape[1]<2:
            raise ValueError(name)
        frame = frame.sample(min(len(frame),450),random_state=82).reset_index(drop=True)
        path = DATA/'sources'/(key+'.csv')
        frame.to_csv(path,index=False,lineterminator='\n')
        new[key] = dict(source=url,rows=len(frame),columns=list(frame.columns),
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if not new:
        return
    with ProcessPoolExecutor(max_workers=min(6,os.cpu_count() or 1)) as pool:
        trials = []
        for name,rows in zip(new,pool.map(run_source,new.items())):
            trials.extend(rows)
            print(name,len(trials),flush=True)
    path = DATA/'trials.csv'
    old = pd.read_csv(path,float_precision='round_trip')
    result = pd.concat([old[~old.source.isin(new)],pd.DataFrame(trials)],ignore_index=True)
    result.to_csv(DATA/'expanded.tmp',index=False)
    (DATA/'expanded.tmp').replace(path)
    (DATA/'manifest.json').write_text(json.dumps({**manifest,**new},indent=2,sort_keys=True))


if __name__=='__main__':
    expand()
