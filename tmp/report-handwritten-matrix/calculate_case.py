import contextlib
from fractions import Fraction as Q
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

task=Path(__file__).resolve().parent
source='''def f(x1, x2):
    return x1*x1 + x2*x2 - 5, x1*x2 - 2
'''
domains={'x1':('1.6','2'),'x2':('1','1.4')}
with (task/'solver-trace.txt').open('w',encoding='utf-8') as log,contextlib.redirect_stdout(log):
    graph=build_computation_graph(source,{'x1':Q(9,5),'x2':Q(6,5)},'f')
    records=identify_critical_operations(graph)
    roots=apply_coupled_boundary_newton(records,graph,domains,equation_source='program_outputs',
          tolerance=1e-8,max_iterations=50,max_seconds=30,hard_timeout=False)
    coverage=apply_joint_interval_newton(records,graph,domains,roots_only=True,
          max_seconds=30,hard_timeout=False)
    candidates=form_candidate_input_intervals(graph,domains,coverage,epsilon='0.05',hard_timeout=False)
    checked=verify_vector_boxes(graph,candidates,max_seconds=30,max_samples=10000,max_subdivisions=64)
assert roots['status']=='VERIFIED_ROOT' and roots['subdivisions']==0
assert checked['boxes'][0]['verified_region']=='CERTIFIED'
assert candidates['candidate_boxes'][0]['box']==coverage['initial_box']
data=dict(source=source,domains=domains,root_result=roots,coverage=coverage,candidates=candidates,verification=checked)
(task/'calculated-case.json').write_text(json.dumps(data,indent=2,default=str),encoding='utf-8')
check=roots['newton_checks'][0]
print('CERTIFICATE',check['existence_certificate'])
print('FINAL',check['box'])
def small(v):
    if isinstance(v,dict):return {k:small(w) for k,w in v.items()}
    if isinstance(v,list):return [small(w) for w in v]
    try:return v if len(str(v))<22 else f'{float(Q(v)):.15g}'
    except (ValueError,TypeError):return v
for i,h in enumerate(check['history']):
    print(i,json.dumps(small({key:h.get(key) for key in ('box','midpoint','f_midpoint','jacobian','inverse_enclosure','correction','newton_box','intersection','operator')})))
print('CANDIDATES',candidates['candidate_boxes'])
print('VERIFY',[(x['box'],x['verified_region']) for x in checked['boxes']])
