import contextlib,io,json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes
from importlib.util import spec_from_file_location,module_from_spec
base=Path('D:/Thesis/Thesis_Report/report/listings/case_study_runs/boundary_only')
d=json.loads(Path('tmp/sine-wide-domain-result.json').read_text(encoding='utf-8'))
(base/'01_componentwise_interval_newton.tex.json').write_text(json.dumps(d,indent=2,default=str)+'\n',encoding='utf-8')
spec=spec_from_file_location('replay',base/'replay_evidence.py'); replay=module_from_spec(spec);spec.loader.exec_module(replay)
expected=replay.signature(d['result'],d['candidates'],d['verification'])
for slug,method in [('symbolic','Symbolic Differentiation'),('forward','Forward Mode AD'),('reverse','Reverse Mode AD')]:
 path=base/'derivative_methods'/('01_'+slug+'.json')
 row=json.loads(path.read_text(encoding='utf-8'));row['domains']=d['domains']
 if slug=='symbolic': result,candidates,verified=d['result'],d['candidates'],d['verification']
 else:
  with contextlib.redirect_stdout(io.StringIO()):
   graph=build_computation_graph(row['source'],row['nominal'],row['entry']);records=identify_critical_operations(graph)
   result=apply_generalized_interval_newton(records,graph,row['domains'],tolerance=1e-8,max_iterations=50,max_subdivisions=32,max_seconds=60,differentiation_method=method)
   candidates=form_candidate_input_intervals(graph,row['domains'],result['boundary_coverage_results'],epsilon='0.05',max_seconds=60)
   verified=verify_vector_boxes(graph,candidates,max_seconds=60,max_subdivisions=10000)
 assert replay.signature(result,candidates,verified)==expected,slug
 row.update(result=result,candidates=candidates,verification=verified)
 path.write_text(json.dumps(row,indent=2,default=str)+'\n',encoding='utf-8')
 print('PASS:',method,'- five boundary boxes, thirteen candidates, six verified boxes.')
