import csv
import hashlib
import json
import re
from collections import Counter
from decimal import Decimal,localcontext,ROUND_FLOOR,ROUND_CEILING
from fractions import Fraction
from pathlib import Path
import sympy as sp

REPO=Path(__file__).resolve().parents[1]
REPORT=Path(r'D:/Thesis/Thesis_Report/report')
BASE=REPORT/'listings/case_study_runs'
CASES=REPORT/'sections/case_studies'
SPEC=[('04_division','Division','case:critical-01_division'),('05_reciprocal','Reciprocal','case:critical-28_reciprocal'),('06_reciprocal_product','Reciprocal product','case:critical-29_reciprocal_product'),('08_branch_boundary','Branch boundary','case:critical-22_gt'),('09_logarithm','Natural logarithm','case:critical-05_log'),('10_absolute_value','Absolute value','case:critical-07_abs'),('14_minimum','Minimum selector','case:critical-10_min'),('15_maximum','Maximum selector','case:critical-11_max'),('17_sqrt','Square root','case:critical-04_sqrt')]

def esc(s):return str(s).replace('_',r'\_').replace('%',r'\%').replace('&',r'\&')
def rat(s):return sp.latex(sp.Rational(str(s)))
def dec(s,upper=False,places=4):
    f=Fraction(s)
    if f.denominator==1:return str(f.numerator)
    with localcontext() as ctx:
        ctx.prec=300
        v=(Decimal(f.numerator)/Decimal(f.denominator)).quantize(Decimal(1).scaleb(-places),rounding=ROUND_CEILING if upper else ROUND_FLOOR)
        return format(v,'f').rstrip('0').rstrip('.') if v else '0'
def span(b):return '['+dec(b[0])+','+dec(b[1],True)+']'
def matrix(b,inline=False):
    if not b:return r'\varnothing'
    if len(b)==1:return span(next(iter(b.values())))
    s=r'\begin{gathered}'+r'\\{}'.join(span(v) for v in b.values())+r'\end{gathered}'
    return s
def boxmath(b):return '$'+matrix(b)+'$'

def iteration_table(folder,d):
    key=d['key'];r=d['result']['newton_results'];names=list(d['nominal'])
    rows=[];csvrows=[];ncount=kcount=0
    actions={'SUBDIVIDED':'S','UNRESOLVED':'U','CERTIFIED':'C','NO_ROOT':'E'}
    for ci,check in enumerate(r['newton_checks'],1):
        groups=[];ni=ki=0
        for hi,h in enumerate(check.get('history',[]),1):
            kind='K' if h.get('operator')=='KRAWCZYK' else 'N'
            if kind=='N':ni+=1;ncount+=1;idx=ni
            else:ki+=1;kcount+=1;idx=ki
            sig=(kind,matrix(h['box']),matrix(h['newton_box']),matrix(h.get('intersection',{})))
            if groups and groups[-1]['sig']==sig and kind=='N':groups[-1]['last']=idx
            else:groups.append(dict(sig=sig,first=idx,last=idx))
            csvrows.append(dict(attempt=ci,stored_step=hi,kind=kind,kind_index=idx,
                input_box=json.dumps(h['box']),midpoint=json.dumps(h.get('midpoint')),
                function_at_midpoint=json.dumps(h.get('f_midpoint')),
                derivatives=json.dumps(h.get('gradient',h.get('jacobian'))),
                coordinate_calculations=json.dumps(h.get('coordinate_steps')),
                preconditioner=json.dumps(h.get('preconditioner')),
                contraction_norm=h.get('contraction_norm',''),newton_image=json.dumps(h['newton_box']),
                intersection=json.dumps(h.get('intersection')),attempt_disposition=check.get('disposition','')))
        for gi,g in enumerate(groups):
            kind,old,image,new=g['sig'];a=g['first'];b=g['last']
            step=kind+str(a)+(('--'+str(b)) if a!=b else '')
            action=actions.get(check.get('disposition'),'--') if gi==len(groups)-1 else '--'
            rows.append(f'{ci} & {step} & ${old}$ & ${image}$ & ${new}$ & {action}'+r'\\')
    with (BASE/folder/(key+'_iterations.csv')).open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(csvrows[0]));writer.writeheader();writer.writerows(csvrows)
    txt=r'\paragraph{Recorded iterations.}'+'\n'
    txt+=f"${len(r['newton_checks'])}$ local attempts; ${ncount}$ Newton row sweeps; ${kcount}$ stored Krawczyk checks. Coordinate order: $("+','.join(sp.latex(sp.Symbol(n)) for n in names)+')$.\n'
    txt+=r'''\begingroup\scriptsize\setlength{\tabcolsep}{3pt}
\begin{longtable}{@{}p{0.045\linewidth}p{0.11\linewidth}p{0.245\linewidth}p{0.245\linewidth}p{0.245\linewidth}p{0.04\linewidth}@{}}
\caption{'''+esc(key)+r''': all stored iterations (outward display bounds).}\\
\toprule Try & Step & Current $X$ & Newton/Krawczyk image & Intersection $X^+$ & End\\\midrule\endfirsthead
\toprule Try & Step & Current $X$ & Newton/Krawczyk image & Intersection $X^+$ & End\\\midrule\endhead
'''
    txt+='\n'.join(rows)+'\n'+r'\bottomrule\end{longtable}\endgroup'+'\n'
    return txt

def data_block(d):
    s=r'\begin{lstlisting}[language=Python]'+'\n'+d['source']+r'\end{lstlisting}'+'\n'
    names=list(d['nominal'])
    nominal='('+','.join(rat(d['nominal'][n]) for n in names)+')^T' if len(names)>1 else rat(d['nominal'][names[0]])
    s+=r'\['+'\n'+r' m='+nominal+r',\qquad D='+matrix(d['domains'])+r',\qquad \varepsilon=\frac1{20}.'+'\n'+r'\]'+'\n'
    if d['key']=='17_sqrt':s+='Application override: $x=4$, replacing the file assignment $16$ so that $m\\in[-10,10]$.\n'
    return s

def root_summary(d):
    r=d['result']['newton_results'];counts=Counter(a.get('uniqueness_scope') or 'existence_only' for a in r['R'])
    s=r'\paragraph{Certificate and stopping result.}'+'\n'
    relation=r'\subseteq' if d['key']=='03_overdetermined' else '='
    s+=r'\['+'\n'+r' |R|='+str(len(r['R']))+r',\quad |U|='+str(len(r['U']))+r',\quad s='+str(r['subdivisions'])+r',\quad \texttt{'+r['status']+r'},\qquad X_{\rm final}'+relation+matrix(r['final_boundary_matrix'])+'.\n'+r'\]'+'\n'
    if counts:
        s+='Records: '+', '.join(str(v)+' '+esc(k).replace(r'\_', ' ') for k,v in counts.items())+'.\n'
    if r['status']=='INCOMPLETE':s+='No candidates; Verify disabled. No verified safe region was established by this run.\n'
    return s

def verification(d):
    r=d['result'];c=r['safe_region_results'];v=r.get('interval_verification')
    s=r'\paragraph{Candidates and independent verification.}'+'\n'
    if not c['candidate_boxes']:return s+'Candidate formation is deferred because $U\\ne\\varnothing$.\n'
    s+=r'''\begin{center}\small\begin{tabular}{@{}clllll@{}}\toprule
Candidate & Box & Defined & C1 & Path & Region\\\midrule
'''
    for i,a in enumerate(v['boxes'],1):
        candidate=(r'$[1,\ell-1/20]$' if i==1 else r'$[u+1/20,2]$') if d['key']=='03_overdetermined' else boxmath(a['box'])
        s+='$C_'+str(i)+'$ & '+candidate+' & '+a['defined_outputs']+' & '+a['smoothness']+' & '+a['nominal_path']+r' & \texttt{'+a['verified_region']+r'}\\'+'\n'
    s+=r'\bottomrule\end{tabular}\end{center}'+'\n'
    safe=[a['box'] for a in v['boxes'] if a['verified_region']=='CERTIFIED']
    if d['key']!='03_overdetermined':s+=r'\[\boxed{\mathcal V='+ (r'\cup'.join(matrix(b) for b in safe) if safe else r'\varnothing')+r'.}\]'+'\n'
    bad=[a for a in v['boxes'] if a.get('counterexample')]
    if bad:
        s+=r'\begin{center}\small\begin{tabular}{@{}lll@{}}\toprule Candidate & Exact counterexample & Failure\\\midrule'+'\n'
        for a in bad:
            i=v['boxes'].index(a)+1;point='('+','.join(rat(x) for x in a['counterexample'].values())+')'
            s+='$C_'+str(i)+'$ & $'+point+'$ & '+('Zero denominator' if d['key']=='02_square' else 'Outside real domain')+r'\\'+'\n'
        s+=r'\bottomrule\end{tabular}\end{center}'+'\n'
    return s

scalar=r'''
\paragraph{Boundary Newton calculation.}
\begin{align*}
 g(x)&=x, & g'(X)&=[1,1],& c&=\frac{-10+10}{2}=0,\\
 [g](c)&=[0,0],&N&=0-\frac{[0,0]}{[1,1]}=[0,0],&
 X^+&=[-10,10]\cap[0,0]=[0,0].
\end{align*}
Second sweep: $[0,0]\mapsto[0,0]$. The certificate on $W=[-10,10]$ is
\[
 C=1,\quad K(W)=0-1[0,0]+(1-1[1,1])[-10,10]=[0,0],\quad \|I-CJ\|=0<1.
\]
This solves the boundary equation $g=0$, not the original program at its
critical input. The margin calculation gives
\[
 E=[-1/20,1/20],\quad C_1=[-10,-1/20],\quad C_2=[1/20,10].
\]
'''

diagonal=r'''
\paragraph{Boundary Newton calculation.}
With coordinates $(u,v)$, $g=u-v$ and $D=[-10,10]^2$:
\[
 c=(0,0)^T,\qquad g(c)=0,\qquad J_g=([1,1]\quad[-1,-1]).
\]
\begin{align*}
 R_u&=0+(-1)[-10,10]=[-10,10],\\
 N_u&=0-R_u/1=[-10,10],\\
 R_v&=0+1[-10,10]=[-10,10],\\
 N_v&=0-R_v/(-1)=[-10,10].
\end{align*}
Thus $X^+=D$. Slice $v=0$: $g(u,0)=u$, $g_u=1$, $K=[0,0]$, norm $0$.
This certifies a slice root, not full coverage of $u=v$.
The first split is in $u$ at zero. For its left child:
\begin{align*}
 X&=[-10,0]\times[-10,10],&c&=(-5,0)^T,&g(c)&=-5,\\
 R_u&=-5-[-10,10]=[-15,5],&N_u&=-5-[-15,5]=[-10,10],\\
 U^+&=[-10,0],&R_v&=-5+([-10,0]+5)=[-10,0],\\
 N_v&=0-[-10,0]/(-1)=[-10,0],&X^+&=[-10,0]^2.
\end{align*}
The right child similarly contracts to $[0,10]^2$.
'''

notes={
 '04_division':r'''\paragraph{Nominal value and boundary.}
\[
 f(2,2)=1,\qquad g(x_0,x_1)=x_1=0,\qquad J_g=([0,0]\quad[1,1]).
\]
\paragraph{Boundary Newton calculation.}
\[
 c=(0,0)^T,\qquad g(c)=0,\qquad
 N_{x_0}:\ \text{skipped }(0\in[0,0]).
\]
\begin{align*}
 R_{x_1}&=0+0([-10,10]-0)=[0,0],\\
 N_{x_1}&=0-[0,0]/[1,1]=[0,0],\\
 X^+&=[-10,10]\times\{0\}.
\end{align*}
Slice $x_0=0$: $g(0,x_1)=x_1$, $K=[0,0]$, norm $0$. First split:
$[-10,0]\times\{0\}$ and $[0,10]\times\{0\}$.
The denominator line is located, but the backend retains unresolved
coverage because slice certificates do not certify every parameter value.
''',
 '05_reciprocal':r'''\paragraph{Nominal value and domain.}
\[f(2)=\frac12,\qquad f(x)=1/x,\qquad x\ne0.\]
'''+scalar+r'''\paragraph{Hand verification.}
\begin{align*}
 [f](C_1)&=1/[-10,-1/20]=[-20,-1/10],\\
 [f](C_2)&=1/[1/20,10]=[1/10,20],\\
 f'(x)&=-1/x^2\quad\text{is continuous on both candidates}.
\end{align*}
There is no sign-dependent selection; both candidates follow the nominal path.
''',
 '06_reciprocal_product':r'''\paragraph{Nominal value and boundary.}
\[
 f(2,2)=\frac14,\qquad g=x_0x_1=0\iff x_0=0\ \text{or}\ x_1=0.
\]
\paragraph{Boundary Newton calculation.}
\[
 c=(0,0)^T,\quad g(c)=0,\quad[g](D)=[-100,100],\quad
 J_g=([-10,10]\quad[-10,10]).
\]
Both derivative intervals contain zero: skip both divisions, giving $X^+=D$.
The exact witness $(0,0)$ proves existence only. After splitting $x_0$,
the slice $x_0=-5$ gives
\[
 g(-5,x_1)=-5x_1,\quad g_{x_1}=-5,\quad N_{x_1}=0-0/(-5)=0.
\]
It does not cover both axes. Later local boxes can use all $50$ row
sweeps; their small nonzero outward-rounded endpoints must not be
replaced by exact zeros. All $725$ recorded row sweeps are represented
by the grouped ranges in the table and individually in the exact CSV.
''',
 '08_branch_boundary':r'''\paragraph{Nominal branch and boundary.}
\[
 f(x,T)=\begin{cases}x,&x>T,\\T,&x\le T,\end{cases}\quad
 f(1,1/2)=1,\quad g=x-T=0,\quad(u,v)=(x,T).
\]
'''+diagonal,
 '09_logarithm':r'''\paragraph{Nominal value and domain.}
\[f(2)=\ln2,\qquad f(x)=\ln x,\qquad x>0.\]
'''+scalar+r'''\paragraph{Hand verification.}
\[
 C_1<0:\ \ln x\text{ undefined over the reals};\qquad
 [f](C_2)=[\ln(1/20),\ln10],\quad[f'](C_2)=[1/10,20].
\]
''',
 '10_absolute_value':r'''\paragraph{Nominal value and internal selection.}
\[
 f(x)=\begin{cases}-x,&x<0,\\x,&x\ge0,\end{cases}\quad
 f(-2)=2,\quad f'(x)=\begin{cases}-1,&x<0,\\1,&x>0.\end{cases}
\]
At zero the one-sided derivatives differ. Nominal selection: $f=-x$.
'''+scalar+r'''\paragraph{Hand verification.}
\begin{array}{c|c|c|c}
 & f\text{ on the interval} &[f]&[f']\\\hline
 C_1&-x&[1/20,10]&[-1,-1]\\
 C_2&x&[1/20,10]&[1,1]
\end{array}
\]
Both are defined and C1; only $C_1$ uses the nominal internal selection.
The positive candidate's region status is UNKNOWN, not a claim of unsafe outputs.
''',
 '14_minimum':r'''\paragraph{Nominal selector and boundary.}
\[
 f(x_0,x_1)=\begin{cases}x_0,&x_0<x_1,\\x_1,&x_0\ge x_1,\end{cases}
 \quad f(2,3)=2,\quad g=x_0-x_1=0,\quad(u,v)=(x_0,x_1).
\]
'''+diagonal,
 '15_maximum':r'''\paragraph{Nominal selector and boundary.}
\[
 f(x_0,x_1)=\begin{cases}x_1,&x_0<x_1,\\x_0,&x_0\ge x_1,\end{cases}
 \quad f(2,3)=3,\quad g=x_0-x_1=0,\quad(u,v)=(x_0,x_1).
\]
'''+diagonal,
 '17_sqrt':r'''\paragraph{Nominal value and domain.}
\[
 f(4)=2,\quad f(x)=\sqrt{x},\quad x\ge0,\qquad
 f'(x)=\frac1{2\sqrt{x}}\ (x>0).
\]
Zero is defined but is not a C1 point; the Newton derivative below is $g'=1$.
'''+scalar+r'''\paragraph{Hand verification.}
\[
 C_1<0:\ \sqrt{x}\text{ not real};\qquad
 [f](C_2)=[\sqrt{1/20},\sqrt{10}],\quad
 [f'](C_2)=\left[\frac1{2\sqrt{10}},\sqrt5\right].
\]
'''
}
# Balance the absolute-value hand-verification display.
notes['10_absolute_value']=notes['10_absolute_value'].replace(r'\paragraph{Hand verification.}'+'\n'+r'\begin{array}',r'\paragraph{Hand verification.}'+'\n'+r'\['+'\n'+r'\begin{array}')

header=r'''\documentclass[../../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}
\begin{document}
\subsection{Group I: Critical-Operation Case Studies}
\label{sec:critical_operation_cases}

Only the nine uploaded programs are included. Every input domain is
$[-10,10]$. Nominal values are those shown below: unspecified inputs use
$2$, minimum/maximum retain $(2,3)$, branch boundary retains $(1,0.5)$,
absolute value retains $-2$, and square root uses the agreed $4$ override.
Settings: symbolic differentiation, $\tau=10^{-8}$, $50$ local iterations,
$16$ subdivisions, $60$ seconds, precision limit $80$, $\varepsilon=1/20$.

\paragraph{How to read the iteration tables.}
Each table contains every stored Newton row sweep (N) and square Krawczyk
check (K), in queue order. For several inputs, entries are coordinate
intervals in the stated order. End codes: S = subdivided, U = unresolved,
C = full-box certified, E = excluded. End codes apply to the whole local
attempt. Consecutive N sweeps with identical displayed matrices are
grouped as ranges; their exact endpoints need not be equal. Display
bounds are rounded outwards to four decimal places. They do not determine
the stopping decision. K rows use the saved certificate box shown in the
table; it may be larger than the last Newton box. The root record then
intersects the certified enclosure with the contracted box.
Every individual full-precision step, including
midpoints, derivatives and coordinate residuals, is in the corresponding
\path{*_iterations.csv} beside the JSON evidence. No stored step is dropped.

The re-execution matched all previous mathematical results. An independent
rational-interval audit checked all $1100$ Newton row sweeps and six
stored square Krawczyk calculations across both groups. Slice certificate
counts are shown separately from full-box uniqueness. Incomplete root
coverage defers candidates and disables Verify.

\begin{table}[H]\centering\small
\caption{Group I: fresh replay results.}
\begin{tabular}{@{}rlrrrrl@{}}\toprule
Case & Program & $|R|$ & $|U|$ & Cand. & Safe & Root status\\\midrule
'''

text=header;alldata=[]
for i,(key,title,label) in enumerate(SPEC,1):
    d=json.loads((BASE/'uploaded_programs'/(key+'.json')).read_text());alldata.append(d)
    r=d['result']['newton_results'];c=d['result']['safe_region_results'];safe=sum(a['verified_region']=='CERTIFIED' for a in d['result'].get('interval_verification',{}).get('boxes',[]))
    text+=f"{i} & {title} & {len(r['R'])} & {len(r['U'])} & {len(c['candidate_boxes'])} & {safe} & "+r'\texttt{'+r['status']+r'}\\'+'\n'
text+=r'\bottomrule\end{tabular}\end{table}'+'\n'
for d,(key,title,label) in zip(alldata,SPEC):
    text+='\n'+r'\subsubsection{'+title+'}\n'+r'\label{'+label+'}\n'
    text+=data_block(d)+notes[key]+iteration_table('uploaded_programs',d)+root_summary(d)+verification(d)
    text+=r'\noindent Evidence: \path{listings/case_study_runs/uploaded_programs/'+key+r'.json} and \path{'+key+r'_iterations.csv}.'+'\n'
(CASES/'00_critical_operation_cases.tex').write_text(text+r'\end{document}'+'\n',encoding='utf-8')

# Group II: keep the existing three cases, with shorter text and complete recorded tables.
group2=[('01_sine','01_componentwise_interval_newton.tex',r'Underdetermined System (\texorpdfstring{$q<n$}{q<n}): Conditional Sine','sec:case_componentwise_newton'),('02_square','02_matrix_interval_newton.tex',r'Square System (\texorpdfstring{$q=n$}{q=n}): Two Critical Denominators','sec:case_matrix_newton'),('03_overdetermined','08_overdetermined_compatibility.tex',r'Overdetermined System (\texorpdfstring{$q>n$}{q>n}): Compatible Denominator Equations','sec:case_added_overdetermined')]
math2={
 '01_sine':r'''\paragraph{First contraction and slice certificate.}
\begin{align*}
 g(x,p)&=\sin x-p,&g(2,1/2)&=\sin2-1/2>0,&q&=1<n=2,\\
 c&=(0,0)^T,&g(c)&=0,&J_g(D)&=([-1,1]\quad[-1,-1]).
\end{align*}
Skip $x$: $0\in[-1,1]$. For $p$, the mean-value residual is
$[-10,10]$, tightened by the partial-midpoint evaluation:
\[
 R_p=[-10,10]\cap\sin([-10,10])=[-1,1],\qquad
 N_p=0-[-1,1]/[-1,-1]=[-1,1].
\]
\[
 X^+=[-10,10]\times[-1,1].
\]
Second sweep: unchanged. Slice $x=0$: $g(0,p)=-p$, $C=-1$, $K=[0,0]$,
norm $0$. First record: $B_1=\{(0,0)\}$, $W_1=\{0\}\times[-1,1]$.
Relative widths are $1$ in $x$ and $0.1$ in $p$; first split: $x=0$.
Settings: $32$ subdivisions; other settings as stated for Group II.
''',
 '02_square':r'''\paragraph{Row contractions, Gauss--Seidel and certificate.}
\[
 F=\begin{pmatrix}x_1-2\\x_2-1\end{pmatrix}=0,\qquad
 J=I,\quad c=(2,1)^T,\quad F(c)=(0,0)^T,\quad q=n=2.
\]
\begin{align*}
 N_{x_1}&=2-0/1=2,&X^{(1)}&=\{2\}\times[0.6,1.4],\\
 N_{x_2}&=1-0/1=1,&X^{(2)}&=\{(2,1)\}.
\end{align*}
Preconditioned Gauss--Seidel uses $C=I$, $CJ=I$, $-CF(c)=0$:
\[
 x_1-c_1=0,\quad x_2-c_2=0\quad\Longrightarrow\quad X=\{(2,1)\}.
\]
The confirming row sweeps are stored in the table. On $W=D$,
\[
 K(W)=c-IF(c)+(I-IJ)(W-c)=\{(2,1)\},\qquad\|I-CJ\|=0.
\]
The boundary point has a full-box uniqueness certificate. Margin:
\[
 E=[1.95,2.05]\times[0.95,1.05].
\]
''',
 '03_overdetermined':r'''\paragraph{Row contractions and compatibility.}
\[
 F=\begin{pmatrix}x^2-2\\2x^2-4\end{pmatrix}=0,\quad
 J(D)=\begin{pmatrix}[2,4]\\{}[4,8]\end{pmatrix},\quad q=2>n=1.
\]
\begin{align*}
 c_1&=3/2,&f_1(c_1)&=1/4,&N_1&=3/2-(1/4)/[2,4]=[11/8,23/16],\\
 c_2&=45/32,&f_2(c_2)&=-23/512,&
 N_2&=45/32-(-23/512)/[11/2,23/4]\\
 &&&&&=[181/128,3983/2816].
\end{align*}
The system rounds these endpoints outwards before subsequent sweeps.
It certifies row $f_1$ on $W=[1,2]$ and proves the omitted row exactly:
\[
 f_2=2f_1,\quad C=1/3,\quad 1-CJ(W)=[-1/3,1/3],
\]
\begin{align*}
 K(W)&=\frac32-\frac13\frac14+[-1/3,1/3]([-1,1]/2)\\
 &=\frac{17}{12}+[-1/6,1/6]=[5/4,19/12]\subset(1,2),\qquad
 \|I-CJ\|=1/3<1.
\end{align*}
The stored image is rounded outwards. Compatibility proof:
\texttt{EXACT\_CONSTANT\_MULTIPLE}, multiplier $2$.
'''
}
for key,filename,title,label in group2:
    d=json.loads((BASE/'simultaneous_three'/(key+'.json')).read_text());r=d['result']['newton_results']
    s=r'\documentclass[../../report.tex]{subfiles}'+'\n'+r'\AtBeginDocument{\setcounter{chapter}{1}}'+'\n'+r'\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}'+'\n'+r'\begin{document}'+'\n'+r'\subsubsection{'+title+'}\n'+r'\label{'+label+'}\n'
    s+=data_block(d)+math2[key]+iteration_table('simultaneous_three',d)+root_summary(d)
    if key=='03_overdetermined':
        bounds=r['R'][0]['box']['x']
        s+=r'\paragraph{Exact final interval and margin calculation.}'+'\n'+r'Let $[\ell,u]$ be the exact root enclosure:'+'\n'+r'\begin{center}\small'+'\n'
        for name,value in zip([r'\ell','u'],bounds):s+='$'+name+r'=\texttt{'+dec(value,name=='u',60)+r'}$\\[2pt]'+'\n'
        s+=r'\end{center}'+'\n'+r'\['+'\n'+r' C_1=[1,\ell-1/20],\qquad C_2=[u+1/20,2],\qquad'+ '\n'+r'\boxed{\mathcal V=C_1\cup C_2.}'+ '\n'+r'\]'+'\n'
        s+='Both denominators are negative on $C_1$ and positive on $C_2$; both outputs are defined and C1. The nominal $3/2$ lies in $C_2$.\n'
    s+=verification(d)
    if key=='02_square':s+='Every candidate contains a zero of an individual denominator, despite excluding the common root. The counterexamples reject the boxes, not every point in them.\n'
    s+=r'\noindent Evidence: \path{listings/case_study_runs/simultaneous_three/'+key+r'.json} and \path{'+key+r'_iterations.csv}.'+'\n'+r'\end{document}'+'\n'
    (CASES/filename).write_text(s,encoding='utf-8')

# Refresh evidence hashes after the rerun and include iteration CSVs.
for folder in ['uploaded_programs','simultaneous_three']:
    path=BASE/folder/'manifest.json';manifest=json.loads(path.read_text())
    manifest['records']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (BASE/folder).glob('[0-9][0-9]_*.json')}
    manifest['iteration_csv_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (BASE/folder).glob('*_iterations.csv')}
    path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')

comparison=json.loads((REPO/'tmp/report_twelve_audit/replay_comparison.json').read_text())
assert len(comparison)==12 and all(a['unchanged_except_timing'] for a in comparison)
(BASE/'replay_comparison.json').write_text(json.dumps(comparison,indent=2),encoding='utf-8')
(BASE/'audit_iteration_arithmetic.py').write_text((REPO/'tmp/audit_iteration_arithmetic.py').read_text().replace("BASE=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs')",'BASE=Path(__file__).resolve().parent'),encoding='utf-8')
print('Written concise calculations, complete grouped iteration tables and exact CSVs for all twelve cases.')
