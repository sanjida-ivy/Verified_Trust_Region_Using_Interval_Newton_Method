"""Replay report listings through the exact public functions called by the UI."""
import contextlib
import json
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes

root = Path(r'D:/Thesis/Thesis_Report/report/sections/case_studies')
out = Path('tmp/current-case-replays')
out.mkdir(exist_ok=True)
specs = [
 ('01_componentwise_interval_newton.tex', 'conditional_sine', {'x':2.,'p':.5}, {'x':('1.5','2.5'),'p':('0','1.5')},32),
 ('02_matrix_interval_newton.tex','f',{'x1':1.8,'x2':1.2},{'x1':('1.6','2'),'x2':('1','1.4')},64),
 ('03_selected_square_block_interval_newton.tex','f',{'x':1.5,'p':.5},{'x':('1','2'),'p':('0','5')},64),
 ('04_preconditioned_krawczyk_fallback.tex','f',{'x':1.5},{'x':('0','2')},64),
 ('05_loop_verified_trust_region.tex','loop_simulation',{'x':1.5},{'x':('0.5','2.5')},32),
]
for filename, entry, nominal, domains, subdivisions in specs:
    print('Running',filename,flush=True)
    source = re.search(r'\\begin\{lstlisting\}\[language=Python\](.*?)\\end\{lstlisting\}',
                       (root / filename).read_text(encoding='utf-8'), re.S).group(1).strip()
    started=time.monotonic()
    with (out / (filename+'.log')).open('w',encoding='utf-8') as log, contextlib.redirect_stdout(log):
        graph=build_computation_graph(source,nominal,entry)
        records=identify_critical_operations(graph)
        result=apply_generalized_interval_newton(records,graph,domains,tolerance=1e-8,
            max_iterations=50,max_subdivisions=subdivisions,max_seconds=60)
        candidates=form_candidate_input_intervals(graph,domains,result['boundary_coverage_results'],
            epsilon='0.05',max_seconds=60)
        verification=verify_vector_boxes(graph,candidates,max_seconds=60,max_subdivisions=10000)
    payload=dict(filename=filename,source=source,entry=entry,nominal=nominal,domains=domains,
        settings=dict(tolerance='1e-8',max_iterations=50,max_subdivisions=subdivisions,
                      total_newton_seconds=60,epsilon='0.05'), records=records,
        result=result,candidates=candidates,verification=verification,elapsed=time.monotonic()-started)
    (out / (filename+'.json')).write_text(json.dumps(payload,indent=2,default=str),encoding='utf-8')
    coverage=result['boundary_coverage_results']
    print(json.dumps(dict(case=filename,complete=not coverage['incomplete'],
        roots=len(coverage['root_vectors']),checks=len(coverage['newton_checks']),
        candidates=len(candidates['candidate_boxes']),
        verification=verification,elapsed=payload['elapsed']),default=str),flush=True)
