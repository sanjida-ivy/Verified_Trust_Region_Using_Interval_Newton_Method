import sys,json,contextlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import sympy as sp
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Apply_Interval_Newton_Method.vector_newton import vector_interval_newton
from Apply_Interval_Newton_Method.rectangular_newton import rectangular_interval_newton
from Apply_Interval_Newton_Method.vector_workflow import verify_vector_boxes
from Find_Cont_Diff_Interval.box_exclusion import form_candidate_input_intervals

def main():
 t=Path(__file__).resolve().parent
 specs=[('matrix', 'def f(x1, x2):\n    a = 1 / (x1**2 + x2**2 - 5)\n    b = 1 / (2*x1*x2 - 2)\n    return a, b\n',{'x1':1.8,'x2':1.2},{'x1':('1.6','2'),'x2':('1','1.4')},['x1**2+x2**2-5','2*x1*x2-2']),
 ('block','def f(x, p):\n    a = 1 / (x*x - p)\n    return a\n',{'x':1.5,'p':0.5},{'x':('1','2'),'p':('0','5')},['x**2-p']),
 ('krawczyk','def f(x):\n    a = 1 / (x*x - 2)\n    return a\n',{'x':1.5},{'x':('0','2')},['x**2-2'])]
 results={}
 with (t/'trace.txt').open('w',encoding='utf-8') as f,contextlib.redirect_stdout(f):
  for name,src,nom,bounds,equations in specs:
   graph=build_computation_graph(src,nom,'f');records=identify_critical_operations(graph)
   coverage=apply_joint_interval_newton(records,graph,bounds,roots_only=True,refine_around_nominal=True,tolerance=1e-8,max_iterations=50,max_subdivisions=64,max_seconds=30)
   candidates=form_candidate_input_intervals(graph,bounds,coverage,epsilon='0.05',max_seconds=30)
   checked=verify_vector_boxes(graph,candidates,max_seconds=30,max_samples=10000,max_subdivisions=64)
   symbols=[sp.Symbol(n,real=True) for n in bounds];expr=[sp.sympify(e,locals=dict(zip(bounds,symbols))) for e in equations]
   if name=='block': aux=rectangular_interval_newton(expr,symbols,bounds,max_iterations=50,max_seconds=30,hard_timeout=False)
   else: aux=vector_interval_newton(expr,symbols,bounds,max_iterations=50,max_seconds=30,hard_timeout=False)
   results[name]=dict(source=src,nominal=nom,domains=bounds,equations=equations,records=records,coverage=coverage,candidates=candidates,verification=checked,auxiliary=aux)
 (t/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
 for name,r in results.items():
  print(name,'coverage incomplete',r['coverage']['incomplete'],'aux',r['auxiliary'].get('status'))
  print('roots',[(b['equation'],b['box']) for b in r['coverage']['root_vectors']])
  print('candidates',r['candidates']['candidate_boxes'])
  print('verified',[(b['box'],b['verified_region']) for b in r['verification']['boxes']])
if __name__=='__main__':main()
