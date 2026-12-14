import contextlib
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
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals

def main():
    task=Path(__file__).resolve().parent
    report=Path('D:/Thesis/Thesis_Report/report/sections/case_studies')
    specs=[
      ('selected_block','03_selected_square_block_interval_newton.tex',{'x':1.5,'p':2.5},{'x':('1','2'),'p':('0','5')}),
      ('krawczyk','04_preconditioned_krawczyk_fallback.tex',{'x':1.5},{'x':('0','2')}),
      ('loop','05_loop_verified_trust_region.tex',{'x':1.5},{'x':('0.5','2.5')}),
    ]
    results={}
    settings=dict(tolerance=1e-8,max_iterations=50,max_subdivisions=32,max_seconds=30,
                  differentiation_method='Symbolic Differentiation')
    with (task/'system-trace.txt').open('w',encoding='utf-8') as log,contextlib.redirect_stdout(log):
      for name,filename,nominal,domains in specs:
        text=(report/filename).read_text(encoding='utf-8')
        source=re.search(r'\\begin\{lstlisting\}[^\n]*\n(.*?)\\end\{lstlisting\}',text,re.S)[1]
        entry=re.search(r'def\s+(\w+)\(',source)[1]
        graph=build_computation_graph(source,nominal,entry)
        records=identify_critical_operations(graph)
        boundary=apply_joint_interval_newton(records,graph,domains,roots_only=True,
                                           refine_around_nominal=True,**settings)
        outputs=apply_coupled_boundary_newton(records,graph,domains,equation_source='program_outputs',**settings)
        candidates=form_candidate_input_intervals(graph,domains,boundary,epsilon='0.05',max_seconds=30)
        verification=verify_vector_boxes(graph,candidates,max_seconds=30,max_samples=10000,max_subdivisions=64)
        assert not boundary['incomplete']
        data=dict(source=source,entry_point=entry,nominal=nominal,domains=domains,settings=settings,
                  records=records,boundary=boundary,output_roots=outputs,candidates=candidates,verification=verification)
        if name=='selected_block':
            assert outputs['status']=='VERIFIED_PATCH'
            assert verification['boxes'][0]['verified_region']=='CERTIFIED'
            assert verification['boxes'][0]['box']=={'x':['1','2'],'p':['0','5']}
            patch=outputs['certified_boxes'][0]
            assert patch['box']=={'x':['1','2'],'p':['1','4']}
            assert Q(1)>Q(1)-Q('.05') and Q(2)+Q('.05')>Q(2)
        elif name=='krawczyk':
            history=outputs['newton_checks'][0]['history']
            assert len(history)==5 and history[0]['operator']=='KRAWCZYK'
            assert all(h['operator']=='INTERVAL_NEWTON' for h in history[1:])
            a,b=Q('1.414213562338'),Q('1.414213562412')
            lo,hi=map(Q,outputs['certified_boxes'][0]['box']['x'])
            assert a<=lo<=hi<=b
            optional=dict(mode='vector_interval_candidates',candidate_boxes=[
              dict(box={'x':['0',str(a-Q('.05'))]},status='CANDIDATE'),
              dict(box={'x':[str(b+Q('.05')),'2']},status='CANDIDATE')])
            optional_checked=verify_vector_boxes(graph,optional,max_seconds=30,max_samples=10000,max_subdivisions=64)
            assert all(r['verified_region']=='CERTIFIED' for r in optional_checked['boxes'])
            assert [r['contains_nominal'] for r in optional_checked['boxes']]==[False,True]
            data.update(selected_candidates=optional,selected_verification=optional_checked)
        else:
            assert [r['nominal_path'] for r in verification['boxes']]==['NO','YES','NO']
            assert verification['boxes'][1]['verified_region']=='CERTIFIED'
            assert verification['boxes'][1]['box']['x']==['21/20','39/20']
        results[name]=data
    (task/'system-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    for name,data in results.items():
        print('\nCASE',name)
        for field in ('boundary','output_roots'):
            r=data[field]
            print(field,{k:r.get(k) for k in ('status','incomplete','search_complete','subdivisions')},
                  'checks',len(r.get('newton_checks',[])),'unresolved',len(r.get('unresolved_boxes',[])))
        print('roots',[(r.get('box'),r.get('existence_certificate')) for r in data['output_roots'].get('certified_boxes',[])])
        print('verified',[(r['box'],r['verified_region'],r['nominal_path']) for r in data['verification']['boxes']])
        if name=='krawczyk':
            print('selected',[(r['box'],r['verified_region'],r['contains_nominal']) for r in data['selected_verification']['boxes']])

if __name__=='__main__':main()
