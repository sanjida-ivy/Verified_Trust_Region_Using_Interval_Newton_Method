import json
from fractions import Fraction as Q
from pathlib import Path

data={p.name[:2]:json.loads(p.read_text()) for p in Path('tmp/current-case-replays').glob('*.tex.json')}
expected={'01':(1,2,1,True),'02':(3,5,5,False),'03':(1,2,2,True),
          '04':(1,2,2,True),'05':(2,3,1,True)}
for key,d in data.items():
    b=d['result']['newton_results'];v=d['verification']['boxes']
    verified=[r for r in v if r['verified_region']=='CERTIFIED']
    nominal=any(r['contains_nominal'] for r in verified)
    assert not b['incomplete']
    assert (len(b['root_vectors']),len(d['candidates']['candidate_boxes']),len(verified),nominal)==expected[key]
    assert all(r['defined_outputs']=='YES' and r['smoothness']=='YES' and r['nominal_path']=='YES' for r in verified)
d=data['02'];r=d['result']['newton_results']['root_vectors']
l=[Q(i['box']['x1'][0]) for i in r];u=[Q(i['box']['x1'][1]) for i in r];e=Q(1,20)
expected_boxes=[{'x1':[Q('1.6'),l[2]-e],'x2':[Q(1),Q('1.4')]},
 {'x1':[l[2]-e,l[1]-e],'x2':[Q(1),Q('1.25')]},
 {'x1':[l[1]-e,l[0]-e],'x2':[Q(1),Q('1.15')]},
 {'x1':[u[1]+e,Q(2)],'x2':[Q('1.25'),Q('1.4')]},
 {'x1':[u[2]+e,u[1]+e],'x2':[Q('1.35'),Q('1.4')]}]
assert [{n:list(map(Q,bounds)) for n,bounds in c['box'].items()} for c in d['candidates']['candidate_boxes']]==expected_boxes
assert sum(len(c['history']) for c in d['result']['newton_results']['newton_checks'])==149
stage=Path('tmp/report-current-case-studies');root=Path(r'D:/Thesis/Thesis_Report/report')
changed={Path('sections/04_validation_and_case_studies.tex')}
changed.update(Path('sections/case_studies')/d['filename'] for d in data.values())
for folder in ('config','sections','frontmatter','appendices'):
    for p in (root/folder).rglob('*.tex'):
        rel=p.relative_to(root)
        if rel not in changed:assert p.read_bytes()==(stage/rel).read_bytes(),rel
print('PASS: all five classifications, exact candidate formulas, all 149 matrix-case boundary sweeps, and unchanged sections outside 1.4.')
