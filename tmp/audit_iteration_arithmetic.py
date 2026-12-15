"""Independent rational-interval checks of every stored Newton and Krawczyk row."""
from fractions import Fraction as F
import json
from pathlib import Path

BASE=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs')
def iv(x):return tuple(map(F,x))
def add(a,b):return a[0]+b[0],a[1]+b[1]
def neg(a):return -a[1],-a[0]
def sub(a,b):return add(a,neg(b))
def mul(a,b):
    t=[x*y for x in a for y in b];return min(t),max(t)
def div(a,b):
    assert not b[0]<=0<=b[1]
    return mul(a,(1/b[1],1/b[0]))
def contains(a,b):return a[0]<=b[0]<=b[1]<=a[1]
def intersect(a,b):
    t=max(a[0],b[0]),min(a[1],b[1]);return t if t[0]<=t[1] else None
def total(items):
    t=(F(0),F(0))
    for item in items:t=add(t,item)
    return t
def point(a):return F(a),F(a)

def audit(d):
    rows=kchecks=skipped=updates=0
    result=d['result']['newton_results']
    for ci,check in enumerate(result['newton_checks'],1):
        for hi,h in enumerate(check.get('history',[]),1):
            box={k:iv(v) for k,v in h['box'].items()}; names=list(box)
            center={k:point(v) for k,v in h.get('midpoint',{}).items()}
            assert all(center[k]==point(sum(box[k])/2) for k in center),(d['key'],ci,hi,'center')
            if 'coordinate_steps' in h:
                rows+=1;current=dict(box);gradient=[iv(v) for v in h['gradient']]
                value=iv(h['f_midpoint'][0]);empty=False
                for step in h['coordinate_steps']:
                    name=step['variable'];j=names.index(name);derivative=iv(step['derivative'])
                    assert derivative==gradient[j]
                    if step.get('skipped'):
                        assert derivative[0]<=0<=derivative[1];skipped+=1;continue
                    assert not derivative[0]<=0<=derivative[1]
                    mean=add(value,total(mul(gradient[k],sub(current[other],center[other])) for k,other in enumerate(names) if other!=name))
                    residual=iv(step['residual'])
                    assert contains(mean,residual),(d['key'],ci,hi,'residual')
                    exact_image=sub(center[name],div(residual,derivative));image=iv(step['image'])
                    assert contains(image,exact_image),(d['key'],ci,hi,'image')
                    assert iv(h['newton_box'][name])==image
                    current[name]=intersect(current[name],image);updates+=1
                    if current[name] is None:empty=True;break
                if 'intersection' in h:
                    assert not empty
                    assert current=={k:iv(v) for k,v in h['intersection'].items()},(d['key'],ci,hi,'intersection')
                else:assert empty
            elif h.get('operator')=='KRAWCZYK':
                kchecks+=1;n=len(names)
                jac=[[iv(v) for v in row] for row in h['jacobian']]
                pre=[[iv(v) for v in row] for row in h['preconditioner']]
                residual=[iv(v) for v in h['f_midpoint']]
                matrix=[[sub(point(int(i==j)),total(mul(pre[i][k],jac[k][j]) for k in range(n))) for j in range(n)] for i in range(n)]
                norm=max(sum(max(abs(v[0]),abs(v[1])) for v in row) for row in matrix)
                assert norm==F(h['contraction_norm'])
                for i,name in enumerate(names):
                    image=add(sub(center[name],total(mul(pre[i][k],residual[k]) for k in range(n))),total(mul(matrix[i][j],sub(box[other],center[other])) for j,other in enumerate(names)))
                    assert contains(iv(h['newton_box'][name]),image)
                    if 'intersection' in h:assert intersect(box[name],iv(h['newton_box'][name]))==iv(h['intersection'][name])
    return dict(case=d['key'],row_sweeps=rows,coordinate_updates=updates,skipped_zero_derivatives=skipped,krawczyk_checks=kchecks,arithmetic='PASS')

if __name__=='__main__':
    results=[]
    for folder in ['uploaded_programs','simultaneous_three']:
        for path in sorted((BASE/folder).glob('[0-9][0-9]_*.json')):
            result=audit(json.loads(path.read_text()));results.append(result);print(result)
    (BASE/'iteration_arithmetic_audit.json').write_text(json.dumps(results,indent=2))
