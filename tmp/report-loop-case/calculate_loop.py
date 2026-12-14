"""Check every reported loop boundary, candidate, and verification decision."""
import contextlib
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals

root=Path(__file__).resolve().parent
source='''def loop_simulation(x):
    y = x
    while y < 3:
        y = y + 1
    return 1 / (y - 4)

x = 1.5
result = loop_simulation(x)
'''
nominal={'x':1.5}
domains={'x':('0.5','2.5')}
with (root/'solver-trace.txt').open('w',encoding='utf-8') as log,contextlib.redirect_stdout(log):
    graph=build_computation_graph(source,nominal,'loop_simulation')
    records=identify_critical_operations(graph)
    coverage=apply_joint_interval_newton(records,graph,domains,roots_only=True,
        refine_around_nominal=True,tolerance=1e-8,max_iterations=50,
        max_subdivisions=32,max_seconds=30,hard_timeout=False)
    assert not coverage['incomplete'] and coverage['subdivisions']==0
    candidates=form_candidate_input_intervals(graph,domains,coverage,epsilon='0.05',
                                             max_seconds=30,hard_timeout=False)
    checked=verify_vector_boxes(graph,candidates,max_seconds=30,max_samples=10000,max_subdivisions=64)
    actual=[row['box']['x'] for row in candidates['candidate_boxes']]
    assert actual==[['1/2','19/20'],['21/20','39/20'],['41/20','5/2']],actual
    accepted=[row for row in checked['boxes'] if row.get('verified_region')=='CERTIFIED']
    assert len(accepted)==1 and accepted[0]['box']['x']==['21/20','39/20']
    assert accepted[0]['contains_nominal']
    assert all(row['defined_outputs']=='YES' and row['smoothness']=='YES' for row in checked['boxes'])
    assert [row['nominal_path'] for row in checked['boxes']]==['NO','YES','NO']
data=dict(source=source,nominal=nominal,domains=domains,graph=graph,records=records,
          coverage=coverage,candidates=candidates,verification=checked)
(root/'calculated-loop.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
print('Nominal execution trace:')
print(json.dumps(graph.get('execution_trace'),indent=2))
print('Critical records:')
print(json.dumps(records,indent=2))
print('Newton checks:')
for check in coverage['newton_checks']:
    print(json.dumps(check,indent=2))
print('Final coverage:',coverage['root_vectors'])
print('Candidates:',candidates['candidate_boxes'])
for row in checked['boxes']:
    print('Verification:',{key:row.get(key) for key in ('box','status','defined_outputs','smoothness','nominal_path','verified_region','contains_nominal','certified_pieces')})
