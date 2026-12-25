"""Create an upload-ready CSV per source and a separate answer key."""
import csv
import random
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1]/'sample-data'/'benchmark'


def generate():
    chosen = {'iris':'sepal length (cm)', 'penguins':'body_mass_g','tips':'total_bill'}
    with (DATA/'trials.csv').open() as trials:
        for trial in csv.DictReader(trials):
            chosen.setdefault(trial['source'],trial['column'])
    if set(chosen)!=set(json.loads((DATA/'manifest.json').read_text())):
        raise ValueError('Incomplete source coverage')
    (DATA/'demo').mkdir(exist_ok=True)
    with (DATA/'demo-key.csv').open('w',newline='') as answers:
        key = csv.writer(answers,lineterminator='\n')
        key.writerow(['file','csv_line_including_header','column','original_value'])
        for source,target in sorted(chosen.items()):
            with (DATA/'sources'/(source+'.csv')).open() as f:
                header,*rows = csv.reader(f)
            col = header.index(target)
            name = source+'-missing.csv'
            for i in sorted(random.Random(101).sample(range(len(rows)),round(.15*len(rows)))):
                key.writerow([name,i+2,target,rows[i][col]])
                rows[i][col]=''
            with (DATA/'demo'/name).open('w',newline='') as f:
                writer = csv.writer(f,lineterminator='\n')
                writer.writerows([header,*rows])


if __name__=='__main__':
    generate()
