import contextlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes

out=Path('tmp/additional-method-replays');out.mkdir(exist_ok=True)
specs=[]
for path in Path('tmp/current-case-replays').glob('*.tex.json'):
    d=json.loads(path.read_text());d['id']=d['filename'][:2];specs.append(d)
def add(id,source,nominal,domains,subdivisions=64,iterations=50):
    specs.append(dict(id=id,source=source,entry='f',nominal=nominal,domains=domains,
        settings=dict(max_iterations=iterations,max_subdivisions=subdivisions,total_newton_seconds=60,
                      tolerance='1e-8',epsilon='0.05')))
add('06', '''def f(x, y):
    if x + y >= 0:
        return x*x + y*y - 5, x*y - 2
    return x - y, x + y''', {'x':1.8,'y':1.2},{'x':('1.6','2'),'y':('1','1.4')})
add('07', '''def f(x, p):
    if x > 0:
        return x*x - p
    return -p''', {'x':1.5,'p':.5},{'x':('1','2'),'p':('0','5')})
add('08', '''def f(x):
    if x > 0:
        g = x*x - 2
        return g, 2*g
    return x - 1, 2*x - 2''', {'x':1.5},{'x':('1','2')})
add('08b', '''def f(x):
    if x > 0:
        g = x*x - 2
        return g, g + 1
    return x, x + 1''', {'x':1.5},{'x':('1','2')})
add('09', '''def f(x):
    if x >= -1:
        return x*x - 2
    return x + 10''', {'x':1.5},{'x':('0','2')})
add('10', '''def f(x):
    if x > -2:
        return x*x
    return x + 4''', {'x':.5},{'x':('-1','1')},2,3)
for d in specs:
    if len(sys.argv)>1 and d['id'] not in sys.argv[1:]:continue
    for label,method in [('symbolic','Symbolic Differentiation'),('forward','Forward Mode AD'),('reverse','Reverse Mode AD')]:
        print(d['id'],method,flush=True)
        with (out/(d['id']+'_'+label+'.log')).open('w',encoding='utf-8') as log,contextlib.redirect_stdout(log):
            graph=build_computation_graph(d['source'],d['nominal'],d['entry'])
            records=identify_critical_operations(graph)
            result=apply_generalized_interval_newton(records,graph,d['domains'],tolerance=1e-8,
                max_iterations=d['settings']['max_iterations'],max_subdivisions=d['settings']['max_subdivisions'],
                max_seconds=60,differentiation_method=method)
            candidates=form_candidate_input_intervals(graph,d['domains'],result['boundary_coverage_results'],
                epsilon='0.05',max_seconds=60)
            verification=verify_vector_boxes(graph,candidates,max_seconds=60,max_subdivisions=10000)
        payload={k:v for k,v in d.items() if k in ('id','source','entry','nominal','domains','settings')}
        payload.update(method=method,records=records,result=result,candidates=candidates,verification=verification)
        (out/(d['id']+'_'+label+'.json')).write_text(json.dumps(payload,indent=2,default=str),encoding='utf-8')
        o=result['output_root_results'];b=result['boundary_coverage_results']
        print(json.dumps(dict(id=d['id'],method=method,route=result['newton_framework']['output_method'],
            operators=result['newton_framework']['operators_observed'],output_status=o['status'],
            output_roots=len(o['certified_boxes']),output_checks=len(o['newton_checks']),
            boundary_complete=not b['incomplete'],boundary_boxes=len(b['root_vectors']),
            verified=verification['verified_region_totals'])),flush=True)
