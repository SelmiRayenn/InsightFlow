"""Build an objective-specific annotation corpus, independent of cleaning experiments."""
import csv
import hashlib
import io
import json
import random
import shutil
import statistics
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'sample-data'/'benchmark'
OUT = ROOT/'sample-data'/'domains'
GROUPS = {'Train':'id','TravelMode':'individual','Sitka':'tree','Yogurt':'id',
          'PatentsRD':'fi','EmplUK':'firm','Produc':'state','airfare':'id','TeachingRatings':'prof',
          'Grunfeld':'firm','USAirlines':'firm','NaturalGas':'state','attenu':'event'}
# These should not enter a predictive model just because they are available.
BLOCK = {('saving','sav'):{'cons'},('saving','cons'):{'sav','inc'},
         ('creditcard','card'):{'expenditure'},('charity','respond'):{'gift'},
         ('ncaa_rpi','wins'):{'postrpi'},('ncaa_rpi','postrpi'):{'wins'}}
FIELDS = ['source','domain','objective_id','research_objective','column','role','importance',
          'must_keep','allow_imputation','allow_as_predictor','rationale','annotation_status',
          'reviewed_by','rows','observed_type','missing_cells','imputation_trials',
          'strongest_absolute_r','paired_column','source_url']


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def write(path,fields,rows):
    with path.open('w',encoding='utf-8',newline='') as out:
        w=csv.DictWriter(out,fieldnames=fields,lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def snapshot(item,fields,original):
    name=item.split('/')[-1]
    key=name.lower()
    group=GROUPS.get(name)
    if '/' not in item:
        path=BASE/'sources'/(key+'.csv')
        url=original[key]['source']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=original[key]['sha256']:
            raise ValueError('Changed original '+key)
    else:
        path=OUT/'sources'/(key+'.csv')
        url='https://vincentarelbundock.github.io/Rdatasets/csv/'+item+'.csv'
        if not path.exists():
            raw=ROOT/'.private'/'domain'/(name+'.csv')
            if raw.exists():
                payload=raw.read_bytes()
            else:
                import httpx
                payload=httpx.get(url,timeout=30).raise_for_status().content
            rows=csv.DictReader(io.StringIO(payload.decode('utf-8-sig')))
            selected=set(fields+([group] if group else []))
            keep=[c for c in rows.fieldnames if c in selected]
            if set(keep)!=selected:
                raise ValueError(item)
            write(path,keep,({c:r[c] for c in keep} for r in rows))
    return key,path,url,group


def describe(rows):
    data={}
    for c in rows[0]:
        values=[r[c] for r in rows if r[c] not in ('','NA','NaN')]
        try:
            nums=[float(v) for v in values]
            kind='numeric'
        except ValueError:
            nums=[]
            kind='text'
        if len(set(values))==1:
            kind='constant'
        data[c]=[kind,len(rows)-len(values),nums if len(nums)==len(rows) and kind=='numeric' else []]
    for c,(kind,absent,nums) in data.items():
        choices=[(abs(statistics.correlation(nums,v[2])),other) for other,v in data.items()
                 if other!=c and nums and v[2]]
        score,partner=max(choices,default=(None,''))
        yield c,kind,absent,round(score,5) if score is not None else '',partner


def label(c,cols,key,group,kind):
    if c==cols[0]:
        return 'outcome',5,'no','no','The question measures this outcome. Preserve observed values and keep it out of the inputs.'
    if c==cols[1]:
        return 'focal variable',5,'review','yes','The comparison is defined by this field. Weak correlation does not change its relevance.'
    if c in BLOCK.get((key,cols[0]),set()):
        return 'restricted',1,'no','no','Potential outcome proxy or information available too late for this objective.'
    if kind=='constant':
        return 'reference',3,'no','no','Fixed reference value in this sample. Retain for interpretation only.'
    if c==group:
        return 'group key',3,'no','no','Repeated observations share this key. Use it for grouping, not as an input.'
    if c in cols[2:]:
        return 'supporting',4,'review','review','Selected for interpreting the comparison. Check timing and suitability before modeling.'
    return 'secondary',2,'review','review','Outside the main comparison. Keep available for other objectives.'


def build():
    (OUT/'sources').mkdir(parents=True,exist_ok=True)
    baseline=json.loads((BASE/'manifest.json').read_text())
    counts=Counter((r['source'],r['column']) for r in read(BASE/'trials.csv'))
    manifest={}
    annotations=[]
    with (OUT/'objectives.psv').open(encoding='utf-8') as f:
        table=list(csv.reader(f,delimiter='|'))[1:]
    for item,domain,qa,fa,qb,fb in table:
        key,path,url,group=snapshot(item,(fa+' '+fb).split(),baseline)
        rows=read(path)
        names=list(rows[0])
        assert key not in manifest and qa!=qb
        manifest[key]=dict(domain=domain,source=url,rows=len(rows),columns=names,
            file=path.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            documentation=url.replace('/csv/','/doc/').replace('.csv','.html') if '/' in item else url)
        details=list(describe(rows))
        for side,question,fields in [('A',qa,fa),('B',qb,fb)]:
            cols=[x if x in names else x.replace('_',' ') for x in fields.split()]
            assert set(cols)<=set(names) and len(set(cols))==len(cols)>=2,(item,cols)
            for c,kind,absent,score,partner in details:
                role,priority,fill,predict,why=label(c,cols,key,group,kind)
                annotations.append(dict(zip(FIELDS,[key,domain,key+'-'+side,question,c,role,priority,
                    'yes' if priority==5 else 'optional',fill,predict,why,'provisional','',len(rows),
                    kind,absent,counts[key,c],score,partner,url],strict=True)))
    assert set(baseline)<=set(manifest)
    assert len(annotations)==len({(r['objective_id'],r['column']) for r in annotations})==2*sum(len(x['columns']) for x in manifest.values())
    assert sum(r['importance']==5 for r in annotations)==4*len(manifest)
    random.Random(2718).shuffle(annotations)
    annotations.sort(key=lambda r:(r['source'],r['objective_id']))
    write(OUT/'annotations.csv',FIELDS,annotations)
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True),encoding='utf-8')
    print(len(manifest),'datasets',len(set(x['domain'] for x in manifest.values())),'domains',
          sum(x['rows'] for x in manifest.values()),'rows',len(annotations)//2,'fields',len(annotations),'ratings')
    print(Counter(r['role'] for r in annotations))
    print('Mixed type sources',len({r['source'] for r in annotations if r['observed_type']=='text'}))


def package():
    manifest=json.loads((OUT/'manifest.json').read_text())
    dest=ROOT.parent/'InsightFlow-domain-data.zip'
    with zipfile.ZipFile(dest.with_suffix('.tmp'),'w',zipfile.ZIP_DEFLATED) as z:
        for meta in manifest.values():
            z.write(ROOT/meta['file'],meta['file'])
        for path in [OUT/'annotations.csv',OUT/'manifest.json',OUT/'objectives.psv',BASE/'trials.csv',BASE/'manifest.json',Path(__file__).resolve()]:
            z.write(path,path.relative_to(ROOT).as_posix())
        z.write(OUT/'README.md','README.md')
    with zipfile.ZipFile(dest.with_suffix('.tmp')) as z:
        assert z.testzip() is None
        for meta in manifest.values():
            assert hashlib.sha256(z.read(meta['file'])).hexdigest()==meta['sha256']
    dest.with_suffix('.tmp').replace(dest)
    shutil.copyfile(OUT/'annotations.csv',ROOT.parent/'InsightFlow-domain-annotations.csv')


if __name__=='__main__':
    build()
    if (OUT/'README.md').exists():
        package()
