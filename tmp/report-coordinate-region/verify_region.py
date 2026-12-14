import contextlib
from fractions import Fraction as Q
import io
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PythonToComputationGraph import build_computation_graph
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes

eps=Q('0.05')
domains={'x1':(Q('1.6'),Q(2)),'x2':(Q(1),Q('1.4'))}
roots={'x1':(Q('1.999999999999'),Q(2)),'x2':(Q(1),Q('1.000000000001'))}
remaining={}
for name,(lo,hi) in domains.items():
    rlo,rhi=roots[name]
    pieces=[(lo,rlo-eps),(rhi+eps,hi)]
    remaining[name]=[pair for pair in pieces if pair[0]<=pair[1]]
    assert len(remaining[name])==1
box={name:list(map(str,pieces[0])) for name,pieces in remaining.items()}
assert box=={'x1':['8/5','1949999999999/1000000000000'],
             'x2':['1050000000001/1000000000000','7/5']}
with contextlib.redirect_stdout(io.StringIO()):
    graph=build_computation_graph('def f(x1,x2):\n return x1*x1+x2*x2-5, x1*x2-2',
                                 {'x1':Q(9,5),'x2':Q(6,5)},'f')
    result=verify_vector_boxes(graph,dict(mode='vector_interval_candidates',
        candidate_boxes=[dict(box=box,status='CANDIDATE')]),max_seconds=30,
        max_samples=10000,max_subdivisions=64)
row=result['boxes'][0]
assert row['verified_region']=='CERTIFIED'
assert all(row[key]=='YES' for key in ('defined_outputs','smoothness','nominal_path'))
assert row['contains_nominal']
Path(__file__).with_name('verified-region.json').write_text(json.dumps(result,indent=2))
print('Coordinatewise exclusions and empty pieces checked. Selected region independently CERTIFIED; contains nominal input.')
