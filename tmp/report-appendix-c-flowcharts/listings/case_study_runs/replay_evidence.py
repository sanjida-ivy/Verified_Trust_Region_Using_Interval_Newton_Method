"""Run from the analysis-repository directory; never overwrite stored evidence."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path.cwd()))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.generalized_framework import apply_generalized_interval_newton
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes

def signature(result,candidates,verification):
    b=result['boundary_coverage_results'];o=result['output_root_results']
    return dict(boundary_complete=not b['incomplete'],boundary_boxes=b['root_vectors'],
        output_status=o['status'],
        output_roots=[dict(box=r['box'],status=r['status'],certificate=r.get('existence_certificate'))
                      for r in o['certified_boxes']],
        output_unresolved=o['unresolved_boxes'],candidates=candidates['candidate_boxes'],
        verification=[{k:r[k] for k in ('box','defined_outputs','smoothness','nominal_path','verified_region')}
                      for r in verification['boxes']])

def replay(path):
    d=json.loads(path.read_text(encoding='utf-8'));s=d['settings']
    with contextlib.redirect_stdout(io.StringIO()):
        graph=build_computation_graph(d['source'],d['nominal'],d['entry'])
        result=apply_generalized_interval_newton(identify_critical_operations(graph),graph,d['domains'],
            tolerance=float(s['tolerance']),max_iterations=s['max_iterations'],
            max_subdivisions=s['max_subdivisions'],max_seconds=s['total_newton_seconds'],
            differentiation_method=d.get('method','Symbolic Differentiation'))
        candidates=form_candidate_input_intervals(graph,d['domains'],result['boundary_coverage_results'],
            epsilon=s['epsilon'],max_seconds=60)
        verified=verify_vector_boxes(graph,candidates,max_seconds=60,max_subdivisions=10000)
    expected=signature(d['result'],d['candidates'],d['verification'])
    actual=signature(result,candidates,verified)
    if expected!=actual:
        fields=[key for key in expected if expected[key]!=actual[key]]
        raise AssertionError(f'{path.name}: replay differs in {fields}; inspect the new run instead of reusing its stored claim.')
    print('PASS:',path.name,'- exact root/candidate bounds and proof classifications match.',flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('records',nargs='+',type=Path,help='A run JSON file, or the derivative_methods directory.')
    args=parser.parse_args()
    for path in args.records:
        paths=sorted(p for p in path.glob('*.json') if any(p.stem.endswith('_'+m) for m in ('symbolic','forward','reverse'))) if path.is_dir() else [path]
        if not paths:raise ValueError(f'No replay records found in {path}')
        for item in paths:replay(item)

if __name__=='__main__':main()
