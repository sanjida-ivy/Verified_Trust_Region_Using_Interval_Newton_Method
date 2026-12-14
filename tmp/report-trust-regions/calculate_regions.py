"""Reproduce boundary roots, epsilon candidates and independent Verify for all cases."""
import contextlib
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals

root=Path(__file__).resolve().parent
sine='''import math
def conditional_sine(x, p):
    c = math.sin(x) - p
    if c >= 0:
        y = c
    else:
        y = c + 1
    return y

x = 2.0
p = 0.5
result = conditional_sine(x, p)
'''
examples=[
 ('componentwise',sine,'conditional_sine',{'x':2.0,'p':0.5},{'x':('1.5','2.5'),'p':('0','1.5')}),
 ('matrix','def f(x,y):\n return x*x-2, y-x','f',{'x':1.5,'y':1.5},{'x':(1,2),'y':(1,2)}),
 ('selected_block','def f(x,p):\n return x*x-p','f',{'x':1.5,'p':2.5},{'x':(1,2),'p':(0,5)}),
 ('krawczyk','def f(x):\n return x*x-2','f',{'x':1.5},{'x':(0,2)}),
]
results={}
with (root/'solver-trace.txt').open('w',encoding='utf-8') as trace,contextlib.redirect_stdout(trace):
 for name,source,entry,nominal,bounds in examples:
    graph=build_computation_graph(source,nominal,entry)
    records=identify_critical_operations(graph)
    coverage=apply_joint_interval_newton(records,graph,bounds,roots_only=True,
        refine_around_nominal=True,tolerance=1e-8,max_iterations=50,
        max_subdivisions=32,max_seconds=30,hard_timeout=False)
    assert not coverage['incomplete'],name
    candidates=form_candidate_input_intervals(graph,bounds,coverage,epsilon='0.05',
                                             max_seconds=30,hard_timeout=False)
    verification=verify_vector_boxes(graph,candidates,max_seconds=30,max_samples=10000,max_subdivisions=64)
    outputs=None
    if name!='componentwise':
        outputs=apply_coupled_boundary_newton(records,graph,bounds,equation_source='program_outputs',
           tolerance=1e-8,max_iterations=50,max_subdivisions=32,max_seconds=30,hard_timeout=False)
        assert outputs['certified_boxes']
    certified=[item for item in verification['boxes'] if item.get('verified_region')=='CERTIFIED']
    assert certified,name
    if name!='componentwise':
        assert len(certified)==1 and certified[0]['box']==coverage['initial_box']
    results[name]=dict(source=source,entry=entry,nominal=nominal,domains=bounds,records=records,
       coverage=coverage,candidates=candidates,verification=verification,output_roots=outputs)
(root/'calculated-regions.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
for name,data in results.items():
 print('\nCASE',name,'boundary checks',len(data['coverage']['newton_checks']))
 print('boundary boxes',data['coverage']['root_vectors'])
 print('candidates',data['candidates']['candidate_boxes'])
 for item in data['verification']['boxes']:
    print('verification', {key:item.get(key) for key in ('box','status','defined_outputs','smoothness','nominal_path','verified_region','contains_nominal')})
 if name=='componentwise':
    for check in data['coverage']['newton_checks']:
     for i,h in enumerate(check.get('history',[])):
        print('ITERATION',i)
        def compact(value):
            if isinstance(value,dict):return {k:compact(v) for k,v in value.items()}
            if isinstance(value,list):return [compact(v) for v in value]
            try:return str(value) if len(str(value))<25 else f'{float(Q(value)):.17g}'
            except (ValueError,TypeError):return value
        print(json.dumps(compact(h),indent=2))
