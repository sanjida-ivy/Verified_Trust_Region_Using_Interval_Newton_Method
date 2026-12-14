from pathlib import Path
import json
from fractions import Fraction as Q

root=Path(r'D:/Thesis/Thesis_Report/report');stage=Path('tmp/report-extended-methods')
replays=Path('tmp/additional-method-replays')
def load(key,mode):return json.loads((replays/(key+'_'+mode+'.json')).read_text())
for path in (root/'sections/case_studies').glob('0[1-5]_*.tex'):
    assert path.read_bytes()==(stage/'sections/case_studies'/path.name).read_bytes()
for key in ('01','02','03','04','05'):
    runs=[load(key,mode) for mode in ('symbolic','forward','reverse')]
    for r in runs[1:]:
        assert r['result']['boundary_coverage_results']['root_vectors']==runs[0]['result']['boundary_coverage_results']['root_vectors']
        assert r['candidates']['candidate_boxes']==runs[0]['candidates']['candidate_boxes']
        assert [(b['box'],b['verified_region']) for b in r['verification']['boxes']]==[(b['box'],b['verified_region']) for b in runs[0]['verification']['boxes']]
evidence=json.loads((replays/'derivative_evidence.json').read_text())
expected={'06':'VERIFIED_ROOT','07':'VERIFIED_PATCH','08':'VERIFIED_ROOT','08b':'NO_ROOT','09':'VERIFIED_ROOT','10':'UNRESOLVED'}
for key,status in expected.items():
    runs=[load(key,mode) for mode in ('symbolic','forward','reverse')]
    assert evidence[key]['symbolic']==evidence[key]['forward']==evidence[key]['reverse']
    base=runs[0]['result']['output_root_results']
    for r in runs:
        o=r['result']['output_root_results']
        assert o['status']==status
        assert [c['box'] for c in o['certified_boxes']]==[c['box'] for c in base['certified_boxes']]
        assert o['unresolved_boxes']==base['unresolved_boxes']
        assert r['result']['boundary_coverage_results']['root_vectors']==[]
        assert not r['result']['boundary_coverage_results']['incomplete']
        assert len(r['candidates']['candidate_boxes'])==1
        v=r['verification']['boxes'][0]
        assert v['verified_region']=='CERTIFIED' and v['contains_nominal']
        assert v['defined_outputs']==v['smoothness']==v['nominal_path']=='YES'
assert load('07','symbolic')['result']['output_root_results']['certified_boxes'][0]['dependent_variables']==['p']
assert load('08','symbolic')['result']['output_root_results']['certified_boxes'][0]['existence_certificate']['kind']=='SUBSYSTEM_WITH_EXACT_IDENTITIES'
h=load('09','symbolic')['result']['output_root_results']['newton_checks'][0]['history']
assert [v['operator'] for v in h]==['KRAWCZYK']+['INTERVAL_NEWTON']*4
u=load('10','symbolic')['result']['output_root_results']['unresolved_boxes']
assert [list(map(Q,v['box']['x'])) for v in u]==[[Q(-27,64),Q(0)],[Q(0),Q(729,8192)]]
for p in (stage/'sections').rglob('*.tex'):
    content=p.read_bytes().replace(b'\r\n',b'')
    assert b'\r' not in content,p
    assert all(c>=32 or c in (9,10) for c in content),p
print('PASS: original five files preserved, 33 derivative runs checked, exact new root/patch/unresolved matrices and trust-region classifications verified.')
