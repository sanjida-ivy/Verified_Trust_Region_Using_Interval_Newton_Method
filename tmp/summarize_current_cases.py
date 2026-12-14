import json
from pathlib import Path
from fractions import Fraction
def box(b):
    return {n:[round(float(Fraction(v)),12) for v in x] for n,x in b.items()}
for p in Path('tmp/current-case-replays').glob('*.json'):
    d=json.loads(p.read_text())
    b=d['result']['newton_results']
    print(p.name)
    print('boundaries',[(r['equation'],box(r['box'])) for r in b['root_vectors']])
    print('checks',[(c['equation'],c['disposition'],len(c['history']),box(c['initial_box']),box(c['box'])) for c in b['newton_checks']])
    print('candidates',[(box(c['box']),v['verified_region']) for c,v in zip(d['candidates']['candidate_boxes'],d['verification']['boxes'])])
    print('outputs',d['result']['output_root_results']['status'],d['result']['output_root_results']['subdivisions'])
