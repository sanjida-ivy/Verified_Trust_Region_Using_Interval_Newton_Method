import json,csv,hashlib,re,sys
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from pathlib import Path
from fractions import Fraction
from decimal import Decimal,localcontext,ROUND_FLOOR,ROUND_CEILING
import sympy as sp
from Apply_Interval_Newton_Method.vector_newton import evaluate_box,box_intervals
REPORT=Path(r'D:/Thesis/Thesis_Report/report'); BASE=REPORT/'listings/case_study_runs/current_algorithm42'; CASES=REPORT/'sections/case_studies'
# Reuse only pure formatting helpers, without executing the old report generator.
scope={'__file__':str(Path('tmp/build_audited_case_tables.py').resolve())}; old=Path('tmp/build_audited_case_tables.py').read_text(); exec(old[:old.index('def iteration_table')],scope)
mat=scope['matrix']; rat=scope['rat']; esc=scope['esc']
def display(x):return '\\[\n'+x+'\n\\]\n'
def vec(values):return r'\begin{pmatrix}'+r'\\'.join(values)+r'\end{pmatrix}'
def matrix(a):return r'\begin{pmatrix}'+r'\\'.join('&'.join(scope['span'](v) for v in row) for row in a)+r'\end{pmatrix}'
def para(title):return '\\paragraph{'+title+'}\n'
def data(d):
 return '\\begin{lstlisting}[language=Python]\n'+d['source']+'\\end{lstlisting}\n'+display('m='+vec([rat(v) for v in d['nominal'].values()])+r',\qquad D='+mat(d['domains'])+r',\qquad\varepsilon=1/20.')
def verification(d):
 r=d['result']; v=r.get('interval_verification'); s=para('Candidate construction and verification.')
 if not v:return s+'Unresolved coverage defers candidate construction; Verify is disabled. No verified safe region is established.\n'
 if d['key']=='03_overdetermined':s+='Let $[\\ell,u]$ be the exact final candidate-root enclosure in the evidence file.\n'+display(r'C_1=[1,\ell-1/20],\qquad C_2=[u+1/20,2].')
 elif len(d['nominal'])==1:s+=display(r'E=[-1/20,1/20],\quad C_1=[-10,-1/20],\quad C_2=[1/20,10].')
 else:s+=display(r'E=[1.95,2.05]\times[0.95,1.05].')
 s+=r'\begin{center}\small\begin{tabular}{@{}clllll@{}}\toprule'+'\n'+r'Box & Input interval & Defined & C1 & Path & Region\\\midrule'+'\n'
 for i,b in enumerate(v['boxes'],1):
  box=(r'[1,\ell-1/20]' if i==1 else r'[u+1/20,2]') if d['key']=='03_overdetermined' else mat(b['box'])
  s+=f'$C_{i}$ & ${box}$ & '+ ' & '.join(b[k] for k in ['defined_outputs','smoothness','nominal_path'])+r' & \texttt{'+b['verified_region']+r'}\\'+'\n'
 s+=r'\bottomrule\end{tabular}\end{center}'+'\n'
 safe=[b for b in v['boxes'] if b['verified_region']=='CERTIFIED']
 if d['key']=='03_overdetermined':region=r'C_1\cup C_2'
 else:region=r'\cup'.join(mat(b['box']) for b in safe) or r'\varnothing'
 s+=display(r'\boxed{\mathcal V='+region+'}.')
 if d['key']=='02_square':s+='Each candidate still intersects an individual singular line ($x_1=2$ or $x_2=1$); excluding their common zero is insufficient.\n'
 return s

def calculation(d):
 r=d['result']['newton_results']; checks=r['newton_checks']; h=checks[0]['history'][0]; names=list(d['nominal']); n=len(names)
 s=para('Boundary system.')+display('F='+vec([sp.latex(sp.sympify(e)) for e in r['equations']])+r'=0,\qquad q='+str(len(r['equations']))+r',\quad n='+str(n)+'.')
 s+=para('Step 1: Initialize.')+display(r'X=D,\quad\tau=10^{-8},\quad\rho=1/2,\quad Q=\{D\},\quad R=U=\varnothing.')
 mapping={sp.Symbol(k):v for k,v in box_intervals(d['domains']).items()}; residuals=[evaluate_box(sp.sympify(e),mapping) for e in r['equations']]; s+=para('Step 2: Exclusion test.')+display('[F](D)='+vec([scope['span']([str(v.lo),str(v.hi)]) for v in residuals])+'.')+'Every component contains zero; retain the initial box.\n'
 s+=para('Step 3: Midpoint and residual.')+display('c='+vec([rat(v) for v in h['midpoint'].values()])+r',\qquad [F](c)='+vec([scope['span'](v) for v in h['f_midpoint']])+'.')
 s+=para('Step 4: Interval Jacobian.')+display('J_F(D)='+matrix(h['jacobian'])+'.')
 s+=para('Step 5: Newton operator (Case '+h['case']+').')
 if h['case']=='A':s+=display('V='+matrix(h['inverse_enclosure'])+r',\qquad N(D)=c-V[F](c)='+mat(h['newton_box'])+'.')
 else:
  s+=display('C='+matrix(h['preconditioner'])+r',\qquad B=CJ_F(D)='+matrix(h['preconditioned_jacobian'])+'.')
  s+=display(r'\widetilde A=\begin{bmatrix}J_F\\B\end{bmatrix},\quad\widetilde b=\begin{bmatrix}-[F](c)\\-C[F](c)\end{bmatrix},\quad\widetilde A d=\widetilde b,\quad d\in D-c.')
  s+=display('d='+mat(h['correction'])+r',\qquad N(D)=c+d='+mat(h['newton_box'])+'.')
 s+=para('Step 6: Intersection.')+display(r'X_{\rm new}=D\cap N(D)='+mat(h.get('intersection',{}))+'.')
 s+=para('Step 7: Stop or continue.')
 if h['unique_verified']:s+=display(r'N(D)\subset\operatorname{int}(D)\quad\Longrightarrow\quad\text{accept a verified unique root}.')
 else:
  wb=h.get('width_before');wa=h.get('width_after')
  if wb:s+=display(r'w(D)='+rat(wb)+r',\qquad w(X_{\rm new})='+rat(wa)+r',\qquad\rho w(D)='+rat(Fraction(wb)/2)+'.')
  s+='Case B does not provide the Case A uniqueness certificate. Continue after sufficient contraction; accept only a candidate enclosure if its width reaches $\\tau$; otherwise subdivide.\n'
 s+=para('Step 8: Subdivision and repeated Newton.')
 if r['subdivisions']:
  first=next(c for c in checks if c.get('disposition')=='SUBDIVIDED'); s+='The first unaccepted box is bisected along $'+sp.latex(sp.Symbol(first['split_variable']))+'$. The first two children are recalculated as follows (outward display bounds):\n'
  s+=r'\begin{center}\small\begin{tabular}{@{}clll@{}}\toprule'+'\n'+r'Child & Input $Y$ & $N(Y)$ & $Y\cap N(Y)$\\\midrule'+'\n'
  for i,ch in enumerate(checks[1:3],1):
   hh=ch['history'][0] if ch['history'] else None
   if hh:s+=f'{i} & $'+mat(hh['box'])+'$ & $'+mat(hh.get('newton_box',{}))+'$ & $'+mat(hh.get('intersection',{}))+r'$\\'+'\n'
  s+=r'\bottomrule\end{tabular}\end{center}'+'\n'+'For each queued child, repeat Steps 2--7 with its own midpoint, residual and Jacobian; subdivide again when required.\n'
 else:s+='No bisection is required. '+('Step 7 accepts the initial Newton result.\n' if h['unique_verified'] else 'Newton contraction continues on the updated interval until the width tolerance is reached.\n')
 if not h['unique_verified'] and not r['subdivisions']:
  s+=r'\begin{center}\small\begin{tabular}{@{}rll@{}}\toprule Iteration & Input $X$ & Updated $X$\\\midrule'+'\n'
  for hh in checks[0]['history']:s+=str(hh['iteration'])+' & $'+mat(hh['box'])+'$ & $'+mat(hh.get('intersection',{}))+r'$\\'+'\n'
  s+=r'\bottomrule\end{tabular}\end{center}'+'\n'
 s+=para('Step 9: Queue result.')+display('|R|='+str(len(r['R']))+r',\quad |U|='+str(len(r['U']))+r',\quad\text{subdivisions}='+str(r['subdivisions'])+r',\quad\texttt{'+r['status']+'}.')
 s+=f"Processed boxes: {len(checks)}; Newton operator evaluations: {sum(len(c['history']) for c in checks)}. "
 if r['U']:s+='The subdivision allowance is exhausted; unresolved boxes are retained in $U$.\n'
 elif r['candidate_boxes']:s+='The width test yields candidate root enclosures, without a verified existence or uniqueness certificate.\n'
 else:s+='The queue is empty and no unresolved box remains.\n'
 s+=verification(d)
 # full trace as CSV beside JSON
 rows=[]
 for i,c in enumerate(checks,1):
  for hh in c['history']:rows.append({'box_number':i,'disposition':c['disposition'],'trace':json.dumps(hh)})
 dest=BASE/('uploaded_programs' if d['key'] not in ['01_sine','02_square','03_overdetermined'] else 'simultaneous_three')
 with (dest/(d['key']+'_iterations.csv')).open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=['box_number','disposition','trace']);w.writeheader();w.writerows(rows)
 s+='Full exact trace: \\path{'+str((dest/(d['key']+'.json')).relative_to(REPORT)).replace('\\','/')+'}.\n'
 return s

spec=[('04_division','Division','case:critical-01_division'),('05_reciprocal','Reciprocal','case:critical-28_reciprocal'),('06_reciprocal_product','Reciprocal product','case:critical-29_reciprocal_product'),('08_branch_boundary','Branch boundary','case:critical-22_gt'),('09_logarithm','Natural logarithm','case:critical-05_log'),('10_absolute_value','Absolute value','case:critical-07_abs'),('14_minimum','Minimum selector','case:critical-10_min'),('15_maximum','Maximum selector','case:critical-11_max'),('17_sqrt','Square root','case:critical-04_sqrt')]
preamble=(CASES/'00_critical_operation_cases.tex').read_text().split(r'\subsection{')[0]
intro=r'''\subsection{Group I: Critical-Operation Case Studies}
\label{sec:critical_operation_cases}
All nine programs were replayed through the application with symbolic differentiation,
$\tau=10^{-8}$, $50$ Newton iterations per box, $16$ subdivisions, $60$ seconds,
precision limit $80$ and $\varepsilon=1/20$. Every input domain is $[-10,10]$.
The square-root replay uses the agreed nominal override $x=4$.
Steps follow Algorithm~\ref{alg:apply-interval-newton}. Case B uses the original
Jacobian rows together with the preconditioned rows in generalized interval
Gauss--Seidel. Decimal interval displays are rounded outwards to four places;
exact endpoints and every iteration are retained in the evidence files.

'''
summary=[];body=''
for key,title,label in spec:
 d=json.loads((BASE/'uploaded_programs'/(key+'.json')).read_text());r=d['result']['newton_results'];v=d['result'].get('interval_verification',{})
 summary.append(title+' & '+str(len(r['R']))+' & '+str(len(r['U']))+' & '+str(r['subdivisions'])+' & '+str(v.get('verified_region_totals',{}).get('CERTIFIED',0))+r' & \texttt{'+r['status']+r'}\\')
 body+=r'\subsubsection{'+title+'}\n'+r'\label{'+label+'}\n'+data(d)+calculation(d)+'\n'
intro+=r'\begin{center}\small\begin{tabular}{@{}lrrrrl@{}}\toprule Program & $|R|$ & $|U|$ & Splits & Safe & Status\\\midrule'+'\n'+'\n'.join(summary)+'\n'+r'\bottomrule\end{tabular}\end{center}'+'\n'
(CASES/'00_critical_operation_cases.tex').write_text(preamble+intro+body+'\\end{document}\n',encoding='utf-8')
for key,filename in [('01_sine','01_componentwise_interval_newton.tex'),('02_square','02_matrix_interval_newton.tex'),('03_overdetermined','08_overdetermined_compatibility.tex')]:
 p=CASES/filename;old=p.read_text();head=old[:old.index(r'\begin{lstlisting}')];d=json.loads((BASE/'simultaneous_three'/(key+'.json')).read_text());p.write_text(head+data(d)+calculation(d)+'\\end{document}\n',encoding='utf-8')
print('Updated all 12 case studies')

