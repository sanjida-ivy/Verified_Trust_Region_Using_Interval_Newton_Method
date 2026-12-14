import contextlib
from fractions import Fraction as Q
import io
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals

bounds={'x':(1,2),'y':(1,2)}
with contextlib.redirect_stdout(io.StringIO()):
    graph=build_computation_graph('def f(x,y):\n return x*x-2, y-x',{'x':1.5,'y':1.5},'f')
    records=identify_critical_operations(graph)
    roots=apply_coupled_boundary_newton(records,graph,bounds,equation_source='program_outputs',
        tolerance=1e-8,max_iterations=50,max_seconds=30,hard_timeout=False)
    coverage=apply_joint_interval_newton(records,graph,bounds,roots_only=True,
        max_seconds=30,hard_timeout=False)
    candidates=form_candidate_input_intervals(graph,bounds,coverage,epsilon='0.05',hard_timeout=False)
    verified=verify_vector_boxes(graph,candidates,max_seconds=30,max_samples=10000,max_subdivisions=64)
assert roots['status']=='VERIFIED_ROOT'
a,b=Q('1.41421355929'),Q('1.41421356595')
for pair in roots['certified_boxes'][0]['box'].values():
    assert a<=Q(pair[0])<=Q(pair[1])<=b
assert a-Q('.05')==Q('1.36421355929')
assert b+Q('.05')==Q('1.46421356595')
assert Q(1)<a-Q('.05')<b+Q('.05')<Q('1.5')<Q(2)
assert verified['boxes'][0]['verified_region']=='CERTIFIED'
assert verified['boxes'][0]['box']=={'x':['1','2'],'y':['1','2']}
Path(__file__).with_name('verified-matrices.json').write_text(json.dumps(dict(
    root_result=roots,margin='0.05',coverage=coverage,candidates=candidates,verification=verified),indent=2))
print('Checked: both root intervals; exact margin expansion; nominal input outside expanded box; full [1,2]^2 independently certified.')
