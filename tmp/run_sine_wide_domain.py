import contextlib, io, json, time
from pathlib import Path
import sys
sys.path.insert(0,str(Path.cwd()))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes
base=Path('D:/Thesis/Thesis_Report/report/listings/case_study_runs/boundary_only')
d=json.loads((base/'01_componentwise_interval_newton.tex.json').read_text(encoding='utf-8'))
d['domains']={'x':['-10','10'],'p':['-10','10']}
started=time.monotonic()
with contextlib.redirect_stdout(io.StringIO()):
 graph=build_computation_graph(d['source'],d['nominal'],d['entry'])
 records=identify_critical_operations(graph)
 result=apply_generalized_interval_newton(records,graph,d['domains'],tolerance=1e-8,max_iterations=50,max_subdivisions=32,max_seconds=60)
 candidates=form_candidate_input_intervals(graph,d['domains'],result['boundary_coverage_results'],epsilon='0.05',max_seconds=60)
 verified=verify_vector_boxes(graph,candidates,max_seconds=60,max_subdivisions=10000)
d.update(records=records,result=result,candidates=candidates,verification=verified)
Path('tmp/sine-wide-domain-result.json').write_text(json.dumps(d,indent=2,default=str)+'\n',encoding='utf-8')
b=result['newton_results']
print('elapsed',time.monotonic()-started,'subdivisions',b['subdivisions'],'incomplete',b['incomplete'],'checks',len(b['newton_checks']),'boundaries',len(b['root_vectors']),'candidates',len(candidates['candidate_boxes']))
for i,r in enumerate(b['root_vectors'],1): print('B',i,r['box'],r['status'])
for i,r in enumerate(verified['boxes'],1): print('C',i,r['box'],r['defined_outputs'],r['smoothness'],r['nominal_path'],r['verified_region'])
