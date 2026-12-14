from pathlib import Path
import json
import sys
import sympy as sp
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from Apply_Interval_Newton_Method.derivatives import interval_jacobian
from Apply_Interval_Newton_Method.vector_newton import box_intervals
from Apply_Interval_Newton_Method.ad_rules import build_tape, ZERO, ONE, rounded

out=Path('tmp/additional-method-replays')
evidence={}
for key in ('06','07','08','08b','09','10'):
    runs={}
    for mode in ('symbolic','forward','reverse'):
        d=json.loads((out/(key+'_'+mode+'.json')).read_text())
        symbols={n:sp.Symbol(n,real=True) for n in d['domains']}
        intervals=box_intervals(d['domains']);box={symbols[n]:v for n,v in intervals.items()}
        eqs=[sp.sympify(s,locals=symbols) for s in d['result']['output_root_results']['equations']]
        jac=interval_jacobian(eqs,list(symbols.values()),box,d['method'])
        runs[mode]=[[[str(v.lo),str(v.hi)] for v in row] for row in jac]
    evidence[key]=runs
x,p=sp.symbols('x p',real=True)
box={x:box_intervals({'x':(1,2)})['x'],p:box_intervals({'p':(0,5)})['p']}
tape,index=build_tape(x*x-p,x,box)
adj=[ZERO for _ in tape];adj[index]=ONE
for i in range(len(tape)-1,-1,-1):
    for ref,partial in zip(tape[i][2],tape[i][3]):adj[ref]=rounded(adj[ref]+adj[i]*partial)
rows=[]
for k,(node,value,refs,partials) in enumerate(tape):
    rows.append(dict(index=k,node=str(node),value=[str(value.lo),str(value.hi)],refs=refs,
                     partials=[[str(v.lo),str(v.hi)] for v in partials],
                     reverse_adjoint=[str(adj[k].lo),str(adj[k].hi)]))
for variable in (x,p):
    tangents=[]
    for i,(node,value,refs,partials) in enumerate(tape):
        t=ONE if node==variable else ZERO
        for ref,partial in zip(refs,partials):t=rounded(t+partial*tangents[ref])
        tangents.append(t)
        rows[i]['forward_'+str(variable)]=[str(t.lo),str(t.hi)]
evidence['actual_tape_x_squared_minus_p']=rows
(out/'derivative_evidence.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print('Collected initial Jacobian matrices for all six new program variants and the actual AD tape.')
