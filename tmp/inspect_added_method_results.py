from pathlib import Path
import json
from fractions import Fraction
def box(b):return {n:[float(Fraction(v)) for v in x] for n,x in b.items()}
for key in ('06','07','08','08b','09','10'):
    d=json.loads(Path('tmp/additional-method-replays/'+key+'_symbolic.json').read_text())
    r=d['result']['output_root_results']
    print(key,r['status'])
    for c in r['certified_boxes']:print('root',box(c['box']),c.get('existence_certificate'))
    for c in r['newton_checks']:
        print('check',c['status'],len(c['history']),c['reason'])
        for h in c['history']:
            print(' step',h.get('operator'),box(h['box']),h.get('midpoint'),h.get('f_midpoint'),
                  box(h.get('newton_box',{})),box(h.get('intersection',{})))
    if key=='07':print('full history',r['newton_checks'][0]['history'])
for key in ('01','02','03','04','05'):
    runs=[json.loads(Path('tmp/additional-method-replays/'+key+'_'+mode+'.json').read_text()) for mode in ('symbolic','forward','reverse')]
    print('Old',key,[(r['method'],len(r['result']['newton_results']['root_vectors']),
          len(r['candidates']['candidate_boxes']),r['verification']['verified_region_totals']) for r in runs])
    print('sameboundary',runs[0]['result']['newton_results']['root_vectors']==runs[1]['result']['newton_results']['root_vectors']==runs[2]['result']['newton_results']['root_vectors'])
