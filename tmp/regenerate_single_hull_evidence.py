import contextlib,io,json,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes
base=Path('D:/Thesis/Thesis_Report/report/listings/case_study_runs/boundary_only')
paths=sorted(base.glob('*.tex.json'))+sorted((base/'derivative_methods').glob('*.json'))
archive=base.parent/'refined_boxes_before_single_matrix.zip'
if not archive.exists():
 with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
  for p in paths+[base/'current_evidence_manifest.json',base/'current_implementation.zip',base/'replay_evidence.py']:
   z.write(p,p.relative_to(base).as_posix())
summaries={}; signatures={}
for p in paths:
 d=json.loads(p.read_text(encoding='utf-8')); settings=d['settings']
 with contextlib.redirect_stdout(io.StringIO()):
  graph=build_computation_graph(d['source'],d['nominal'],d['entry'])
  result=apply_generalized_interval_newton(identify_critical_operations(graph),graph,d['domains'],tolerance=float(settings['tolerance']),max_iterations=settings['max_iterations'],max_subdivisions=settings['max_subdivisions'],max_seconds=settings['total_newton_seconds'],differentiation_method=d.get('method','Symbolic Differentiation'))
  assert result['newton_results']['root_vectors']==d['result']['newton_results']['root_vectors'],p.name
  candidates=form_candidate_input_intervals(graph,d['domains'],result['boundary_coverage_results'],epsilon=settings['epsilon'],max_seconds=60)
  verified=verify_vector_boxes(graph,candidates,max_seconds=60,max_subdivisions=10000)
 d.update(result=result,candidates=candidates,verification=verified)
 p.write_text(json.dumps(d,indent=2,default=str)+'\n',encoding='utf-8')
 summary={'hull':candidates['final_boundary_matrix'],'boundaries':len(result['newton_results']['root_vectors']),'candidates':len(candidates['candidate_boxes']),'verified':sum(r['verified_region']=='CERTIFIED' for r in verified['boxes']),'nominal_contained':any(r['verified_region']=='CERTIFIED' and r.get('contains_nominal') for r in verified['boxes'])}
 summaries[p.relative_to(base).as_posix()]=summary
 if p.parent.name=='derivative_methods':
  case=p.stem.rsplit('_',1)[0]
  signature=([r['box'] for r in candidates['candidate_boxes']],[(r['box'],r['defined_outputs'],r['smoothness'],r['nominal_path'],r['verified_region']) for r in verified['boxes']])
  if case in signatures: assert signatures[case]==signature,p.name
  else:signatures[case]=signature
 print('PASS',p.name,'candidates',summary['candidates'],'verified',summary['verified'],'nominal',summary['nominal_contained'],flush=True)
Path('tmp/final-hull-report-summary.json').write_text(json.dumps(summaries,indent=2)+'\n',encoding='utf-8')
