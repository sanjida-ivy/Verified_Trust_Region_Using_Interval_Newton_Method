"""Run the report's actual listing through the public functions used by the UI."""
import contextlib
from decimal import Decimal, localcontext
from fractions import Fraction as Q
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes

def main():
    task=Path(__file__).resolve().parent
    report=Path('D:/Thesis/Thesis_Report/report/sections/case_studies/01_componentwise_interval_newton.tex')
    text=report.read_text(encoding='utf-8')
    source=re.search(r'\\begin\{lstlisting\}[^\n]*\n(.*?)\\end\{lstlisting\}',text,re.S)[1]
    (task/'conditional_sine.py').write_text(source,encoding='utf-8')
    nominal={'x':2.0,'p':0.5}
    bounds={'x':('1.5','2.5'),'p':('0','1.5')}
    settings=dict(tolerance=1e-8,max_iterations=50,max_subdivisions=32,
                  max_seconds=30,differentiation_method='Symbolic Differentiation')
    with (task/'system-trace.txt').open('w',encoding='utf-8') as trace,contextlib.redirect_stdout(trace):
        graph=build_computation_graph(source,nominal,'conditional_sine')
        records=identify_critical_operations(graph)
        coverage=apply_joint_interval_newton(records,graph,bounds,roots_only=True,
                    refine_around_nominal=True,**settings)
        output_roots=apply_coupled_boundary_newton(records,graph,bounds,
                    equation_source='program_outputs',**settings)
        candidates=form_candidate_input_intervals(graph,bounds,coverage,epsilon='0.05',max_seconds=30)
        verification=verify_vector_boxes(graph,candidates,max_seconds=30,max_samples=10000,max_subdivisions=64)
    result=dict(source=source,entry_point='conditional_sine',nominal=nominal,domains=bounds,
       settings=settings,records=records,graph=graph,coverage=coverage,
       output_roots=output_roots,candidates=candidates,verification=verification)
    (task/'system-results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    assert not coverage['incomplete'] and coverage['subdivisions']==0
    assert len(coverage['newton_checks'])==1
    assert len(coverage['newton_checks'][0]['history'])==2
    s=Q(coverage['root_vectors'][0]['box']['p'][0])
    assert [r['box']['p'] for r in candidates['candidate_boxes']]==[
        ['0',str(s-Q('.05'))],['21/20','3/2']]
    assert [r['nominal_path'] for r in verification['boxes']]==['YES','NO']
    assert verification['boxes'][0]['verified_region']=='CERTIFIED'
    with localcontext() as ctx:
        ctx.prec=100
        print('EXACT LOWER ROOT ENDPOINT',format(Decimal(s.numerator)/Decimal(s.denominator),'.60f'))
    def show(v):
        if isinstance(v,dict):return {k:show(w) for k,w in v.items()}
        if isinstance(v,list):return [show(w) for w in v]
        try:return v if len(str(v))<24 else f'{float(Q(v)):.17g}'
        except (ValueError,TypeError):return v
    for k,h in enumerate(coverage['newton_checks'][0]['history']):
        print('SWEEP',k,json.dumps(show(h),indent=2))
    print('OUTPUT ROOT SEARCH',{k:output_roots.get(k) for k in ('status','search_complete','subdivisions','reason','elapsed_seconds')})
    print('OUTPUT COUNTS',{k:len(output_roots.get(k,[])) for k in ('newton_checks','certified_boxes','excluded_boxes','unresolved_boxes')})
    print('CANDIDATES',json.dumps(show(candidates['candidate_boxes'])))
    for row in verification['boxes']:
        print('VERIFY',json.dumps(show({k:row.get(k) for k in ('box','status','defined_outputs','smoothness','nominal_path','verified_region','contains_nominal','certified_pieces')})))

if __name__=='__main__':
    main()
