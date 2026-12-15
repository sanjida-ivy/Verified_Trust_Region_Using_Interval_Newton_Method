import ast
import hashlib
import json
import re
from pathlib import Path
import sympy as sp

REPO=Path(__file__).resolve().parents[1]
REPORT=Path(r'D:/Thesis/Thesis_Report/report')
EVIDENCE=REPORT/'listings/case_study_runs'
UP=EVIDENCE/'uploaded_programs'
CRIT=EVIDENCE/'critical_operations'
CASES=REPORT/'sections/case_studies'

MAP={
 '04_division':('01_division','Division','case:critical-01_division'),
 '05_reciprocal':('28_reciprocal','Reciprocal','case:critical-28_reciprocal'),
 '06_reciprocal_product':('29_reciprocal_product','Reciprocal product','case:critical-29_reciprocal_product'),
 '08_branch_boundary':('22_gt','Strict greater-than comparison: branch boundary','case:critical-22_gt'),
 '09_logarithm':('05_log','Natural logarithm','case:critical-05_log'),
 '10_absolute_value':('07_abs','Absolute value','case:critical-07_abs'),
 '14_minimum':('10_min','Minimum selector','case:critical-10_min'),
 '15_maximum':('11_max','Maximum selector','case:critical-11_max'),
 '17_sqrt':('04_sqrt','Square root','case:critical-04_sqrt'),
}

def begin(key,problem):
    d=json.loads((UP/(key+'.json')).read_text()); dst,title,label=MAP[key]
    s='\n'+r'\subsubsection{'+title+'}\n'+r'\label{'+label+'}\n'
    s+=r'\paragraph{Problem and given data.}'+'\n'+problem+'\n'
    s+=r'The uploaded file is \path{'+key+'.py}. Its source is\n'
    s+=r'\begin{lstlisting}[language=Python]'+'\n'+d['source']+r'\end{lstlisting}'+'\n'
    pairs=', '.join(sp.latex(sp.Symbol(n))+'='+sp.latex(sp.Rational(str(v))) for n,v in d['nominal'].items())
    s+='The run uses nominal inputs $'+pairs+'$, and $[-10,10]$ for every input. '
    s+='The common Group I search settings apply, including symbolic differentiation, $16$ allowed subdivisions, and $\\varepsilon=0.05=1/20$.\n'
    if key=='17_sqrt':
        s+='The file assigns $x=16$, outside the requested domain. For this replay the application input overrides that assignment with the agreed value $m=4$, so nominal output is $\\sqrt4=2$. The listing itself is preserved.\n'
    elif key in ('04_division','05_reciprocal','06_reciprocal_product','09_logarithm'):
        s+='The file supplies no nominal call values; the agreed application inputs are $2$ for each unspecified input.\n'
    return s

def end(key):
    return '\n'+r'The exact source, settings, local histories and enabled/disabled actions are stored in \path{listings/case_study_runs/uploaded_programs/'+key+'.json}.\n\n'

scalar_newton=r'''
\paragraph{Step 2: Solve the critical equation by interval Newton.}
The boundary equation is $g(x)=x=0$, with $g'(x)=1$. This is an equation
for the critical input, not a differentiation of the original program at
an invalid or nonsmooth point. Start with $X^{(0)}=[-10,10]$:
\[
 c=\frac{-10+10}{2}=0,\qquad [g](c)=[0,0],\qquad [g'](X^{(0)})=[1,1].
\]
The derivative interval omits zero, so division is permitted. Substituting
into the interval Newton formula gives
\begin{align*}
 N(X^{(0)})&=c-\frac{[g](c)}{[g'](X^{(0)})}
       =0-\frac{[0,0]}{[1,1]}=[0,0],\\
 X^{(1)}&=X^{(0)}\cap N(X^{(0)})=[-10,10]\cap[0,0]=[0,0].
\end{align*}
A second stored sweep on $[0,0]$ leaves the interval unchanged.
The direct equation $x=0$ has exactly one solution. The stored Krawczyk
check confirms it on $W=[-10,10]$: with $C=1$,
\[
 K(W)=0-1[0,0]+(1-1[1,1])([-10,10]-0)=[0,0].
\]
The contraction bound is $|1-1|=0<1$. Thus there is one full-box
uniqueness record, no unresolved box and no subdivision:
\[
 |R|=1,\quad |U|=0,\quad\texttt{status=COMPLETE},\qquad
 X_{\rm final}=([0,0]).
\]

\paragraph{Step 3: Calculate both candidate intervals.}
Expand the root enclosure by the selected margin:
\[
 E=[0-0.05,0+0.05]=[-0.05,0.05].
\]
The candidate rule retains the two closed intervals, including the faces
at the margin:
\[
 C_-=[-10,0-0.05]=[-10,-0.05],\qquad
 C_+=[0+0.05,10]=[0.05,10].
\]
'''

pieces={}
key='04_division'
pieces[key]=begin(key,'Find the critical denominator and follow the two-input search for $f(x_0,x_1)=x_0/x_1$.')+r'''
\paragraph{Step 1: Evaluate the nominal program and identify its domain.}
At $m=(2,2)^T$, the program returns $2/2=1$. Division requires a nonzero
denominator, so the critical equation and its interval gradient are
\[
 g(x_0,x_1)=x_1=0,\qquad [J_g](D)=([0,0]\quad[1,1]),\qquad
 D=\begin{pmatrix}[-10,10]\\{}[-10,10]\end{pmatrix}.
\]
There is one equation and two inputs ($q=1<n=2$). Its zeros form the line
$x_1=0$, along which the original division is undefined, including $0/0$.

\paragraph{Step 2: Substitute into the componentwise Newton formula.}
The midpoint of $D$ is $c=(0,0)^T$, and $g(c)=0$. The $x_0$ derivative
is zero, so the solver skips that coordinate and keeps $X_0=[-10,10]$.
For $x_1$, its residual has no contribution from the other coordinate:
\[
 R_1=[0,0]+[0,0]([-10,10]-0)=[0,0].
\]
Consequently,
\[
 N_1=0-\frac{[0,0]}{[1,1]}=[0,0],\qquad
 X^+=\begin{pmatrix}[-10,10]\\{}[0,0]\end{pmatrix}.
\]
The next sweep gives the same box. This exactly locates a line of
critical inputs; it does not establish a unique point in two dimensions.

\paragraph{Step 3: Understand the slice certificates and subdivision.}
Fixing $x_0=0$ reduces the boundary equation to $g(0,x_1)=x_1=0$.
The scalar derivative is $1$, so its Krawczyk image is $[0,0]$ with
contraction bound zero. This proves the boundary root only on that fixed
parameter slice. It does not certify coverage for all $x_0\in[-10,10]$.
The first relative widths after contraction are $1$ in $x_0$ and $0$ in
$x_1$, so the queue first bisects $x_0$ at zero. The children are
$[-10,0]\times\{0\}$ and $[0,10]\times\{0\}$. This process repeats
until the shared limit of $16$ subdivisions is used.

\paragraph{Step 4: State the actual application result.}
The run processes $33$ local attempts and stores $33$ parameter-slice
records and $17$ unresolved boxes:
\[
 |R|=33,\quad |U|=17,\quad\texttt{status=INCOMPLETE},\qquad
 X_{\rm final}=\begin{pmatrix}[-10,10]\\{}[0,0]\end{pmatrix}.
\]
Candidate formation returns no boxes, and Verify is disabled. Thus this
run establishes no verified safe region, despite the simple mathematical
description of the denominator boundary.

For a hand check only, division is defined and smooth wherever $x_1\ne0$;
its derivatives are $1/x_1$ and $-x_0/x_1^2$. For instance,
$[-10,10]\times[0.05,10]$ avoids zero in the denominator. This observation
explains the mathematics; that rectangle is not a candidate or certified
region returned by the recorded incomplete run.
'''+end(key)

key='05_reciprocal'
pieces[key]=begin(key,'Solve the scalar denominator-boundary problem for $f(x)=1/x$, then verify the two remaining intervals.')+r'''
\paragraph{Step 1: Identify the critical input.}
The nominal output is $f(2)=1/2$. The numerator is a constant, so the
only domain restriction is $x\ne0$. Thus $g(x)=x$ is the critical
function. Unlike two-input division, this problem has $q=n=1$ and a
single isolated critical point.
'''+scalar_newton+r'''
\paragraph{Step 4: Verify each interval by hand.}
For a nonzero interval $[a,b]$ of one sign, reciprocation reverses the
endpoints: $1/[a,b]=[1/b,1/a]$. Therefore
\begin{align*}
 [f](C_-)&=\frac1{[-10,-1/20]}=[-20,-1/10],\\
 [f](C_+)&=\frac1{[1/20,10]}=[1/10,20].
\end{align*}
Neither denominator interval contains zero. The derivative
$f'(x)=-1/x^2$ is continuous on both intervals. There are no explicit
branches or different active internal selections in this program, so
both pass nominal-path agreement, even though their denominator signs
differ. Independent Verify returns \texttt{CERTIFIED} for both.
\[
 \boxed{\mathcal V=[-10,-0.05]\cup[0.05,10].}
\]
The nominal input $2$ lies in the positive component. These two components
are the returned safe set for the selected margin; the connected
component containing the nominal point is $[0.05,10]$.
'''+end(key)

key='06_reciprocal_product'
pieces[key]=begin(key,'Find the singular inputs of $f(x_0,x_1)=1/(x_0x_1)$ and explain why the current search remains incomplete.')+r'''
\paragraph{Step 1: Factor the boundary equation.}
At the nominal point $(2,2)^T$, the product is $4$ and the output is
$1/4$. The denominator boundary is
\[
 g(x_0,x_1)=x_0x_1=0
 \quad\Longleftrightarrow\quad x_0=0\ \text{or}\ x_1=0.
\]
The zero set consists of both coordinate axes, not just their crossing
at $(0,0)$. There is one equation in two input variables.

\paragraph{Step 2: Calculate the first Newton sweep.}
On $D=[-10,10]^2$,
\[
 c=(0,0)^T,\quad g(c)=0,\quad
 [g](D)=[-100,100],\quad
 [J_g](D)=\bigl([-10,10]\quad[-10,10]\bigr).
\]
Here $\partial g/\partial x_0=x_1$ and
$\partial g/\partial x_1=x_0$. Both derivative intervals contain zero.
Dividing by either one is not permitted, so both coordinate updates are
skipped and $X^+=D$. In particular, substituting a zero midpoint into
an ordinary Newton quotient would require an invalid division by zero.

\paragraph{Step 3: Distinguish an exact witness from coverage of the axes.}
The solver can check $g(0,0)=0$ exactly. This gives one existence record
at the origin without uniqueness. Indeed, $(0,5)$ and $(7,0)$ are also
zeros, which can be checked by multiplication. Fixing either coordinate
at zero makes the sliced equation identically zero, so it cannot produce
an isolated slice root at the first box.

The first split bisects $x_0$ at zero. On the left child, fixing its
midpoint $x_0=-5$ gives the scalar equation $-5x_1=0$ with nonzero
derivative $-5$ and root $x_1=0$. Such slice certificates can be stored
after subdivision, but cannot remove the surrounding unresolved coverage.

\paragraph{Step 4: Read the stopped search and candidate decision.}
After $16$ subdivisions the stored result is
\[
 |R|=33\ (32\text{ slice records and one exact witness}),\quad |U|=17,
 \qquad\texttt{status=INCOMPLETE}.
\]
The combined matrix still spans the initial domain:
\[
 X_{\rm final}=\begin{pmatrix}[-10,10]\\{}[-10,10]\end{pmatrix}.
\]
No candidates are returned, and Verify is disabled. This run therefore
does not establish a verified safe region. By elementary algebra, the
original function is defined and smooth only when both inputs are
nonzero. That description is a hand interpretation, not a replacement
for the incomplete coverage reported by the system.
'''+end(key)

def diagonal_steps(a,b):
    return r'''
\paragraph{Step 2: Perform the first componentwise Newton sweep.}
Write $u='''+a+r'''$ and $v='''+b+r'''$ for clarity. For $g(u,v)=u-v$,
the initial box is $[-10,10]^2$, its midpoint is $(0,0)^T$, and
\[
 g(c)=0,\qquad [g](D)=[-20,20],\qquad
 [J_g](D)=([1,1]\quad[-1,-1]).
\]
The $u$ residual and Newton image are
\begin{align*}
 R_u&=[0,0]+[-1,-1]([-10,10]-0)=[-10,10],\\
 N_u&=0-\frac{[-10,10]}{[1,1]}=[-10,10].
\end{align*}
For $v$ the calculation is
\begin{align*}
 R_v&=[0,0]+[1,1]([-10,10]-0)=[-10,10],\\
 N_v&=0-\frac{[-10,10]}{[-1,-1]}=[-10,10].
\end{align*}
Intersecting these images with the old coordinate intervals leaves the
whole box unchanged. Both coordinates must remain variable: fixing the
other input at its nominal value would solve a different problem.

\paragraph{Step 3: Check a slice and the first subdivision by hand.}
For the parameter slice $v=0$, the equation becomes $u=0$ with derivative
$1$. It has a certified root at $(0,0)$ on that slice; it does not
certify the full diagonal $u=v$. The equal relative widths cause the
first split in $u$, at zero. Consider its left child
$[-10,0]\times[-10,10]$, whose midpoint is $(-5,0)$ and $g(c)=-5$.
Then
\begin{align*}
 R_u&=-5+(-1)[-10,10]=[-15,5],&N_u&=-5-[-15,5]=[-10,10],\\
 U^+&=[-10,0]\cap[-10,10]=[-10,0],\\
 R_v&=-5+([ -10,0]-(-5))=[-10,0],&N_v&=0-\frac{[-10,0]}{-1}=[-10,0].
\end{align*}
Thus this child contracts to $[-10,0]^2$. The right child similarly
contracts to $[0,10]^2$. They still contain segments of the diagonal,
so the solver keeps processing and subdividing.

\paragraph{Step 4: State the actual stopped result.}
The recorded run uses all $16$ subdivisions and processes $33$ local
attempts. It returns $33$ parameter-slice records and $17$ unresolved
boxes, with no full-box uniqueness record:
\[
 |R|=33,\quad |U|=17,\quad\texttt{status=INCOMPLETE},\qquad
 X_{\rm final}=\begin{pmatrix}[-10,10]\\{}[-10,10]\end{pmatrix}.
\]
Candidate formation is deferred and Verify is disabled. No verified
safe region is returned by this run; the existence of slice roots does
not complete coverage of the diagonal.
'''

key='08_branch_boundary'
pieces[key]=begin(key,'Locate the switching boundary while allowing both $x$ and $T$ to vary.')+r'''
\paragraph{Step 1: Write the selected branches and critical equation.}
The program is
\[
 f(x,T)=\begin{cases}x,&x>T,\\T,&x\leq T.\end{cases}
\]
At $(x,T)=(1,1/2)$, $1>1/2$, so the nominal branch returns $1$.
The assigned value $h=x-T$ is $1/2$. The executed comparison supplies
the switching equation $g(x,T)=x-T=0$. There is one equation and two
variables, with variable order $(x,T)$; the boundary is the line $x=T$.
'''+diagonal_steps('x','T')+r'''
\paragraph{Hand interpretation of the nominal branch.}
Away from equality the two expressions are linear. A rectangular box
$X\times H$ follows the nominal true branch if
$\inf X>\sup H$. For example, $[0.9,1.1]\times[0.4,0.6]$ satisfies
$0.9>0.6$, contains $(1,0.5)$, and has output $x$. This is an analytical
example a reader can check; it was not output or certified by the
incomplete run above.
'''+end(key)

key='09_logarithm'
pieces[key]=begin(key,'Separate the logarithm domain boundary, then verify the candidate intervals.')+r'''
\paragraph{Step 1: State the real-domain restriction.}
The nominal output is $\ln2\approx0.6931471806$. The real logarithm is
defined only for $x>0$, so $g(x)=x=0$ identifies its domain boundary.
Unlike absolute value, zero is not a defined output point for this program.
'''+scalar_newton+r'''
\paragraph{Step 4: Verify the negative and positive candidates.}
Every $x\in C_-=[-10,-0.05]$ is negative, so $\ln x$ has no real
value there. For example, the candidate midpoint is
$(-10-0.05)/2=-5.025=-201/40$, a negative input. The system reports
defined outputs NO and region \texttt{UNSAFE} for this candidate.

On $C_+=[0.05,10]$, all inputs are strictly positive. Since logarithm
is increasing and its derivative is $1/x$,
\[
 [f](C_+)=[\ln(0.05),\ln10]
 \approx[-2.9957322736,2.3025850930],\qquad
 [f'](C_+)=[1/10,20].
\]
The decimals illustrate the endpoint values; exact logarithmic
expressions specify the range. The derivative is continuous throughout
the candidate, and the program has no switching branch. The system
reports defined outputs YES, C1 YES, nominal path YES, and region
\texttt{CERTIFIED}. Hence
\[
 \boxed{\mathcal V=[0.05,10],\qquad 2\in\mathcal V.}
\]
'''+end(key)

for key,kind in [('14_minimum','min'),('15_maximum','max')]:
    selected='x_0' if kind=='min' else 'x_1'; other='x_1' if kind=='min' else 'x_0'
    pieces[key]=begin(key,'Locate the tie boundary of the two-input '+('minimum' if kind=='min' else 'maximum')+' selector, then interpret the current search result.')+r'''
\paragraph{Step 1: Evaluate the nominal selection and form its boundary.}
The function can be written as
\[
 f(x_0,x_1)=\begin{cases}'''+selected+r''',&x_0<x_1,\\'''+other+r''',&x_0\geq x_1.\end{cases}
\]
At $(2,3)$, $2<3$, so the selected argument is $'''+selected+r'''$ and
the returned value is $'''+('2' if kind=='min' else '3')+r'''$.
The selector can change at $x_0=x_1$. Its critical function is
$g(x_0,x_1)=x_0-x_1$, one equation in two variables. Away from this
tie the selected output is linear; at the tie the two possible gradient
vectors differ, so the whole two-variable function is not differentiable.
'''+diagonal_steps('x_0','x_1')+r'''
\paragraph{Hand interpretation of a stable selector box.}
For a rectangle $X_0\times X_1$, the strict inequality
$\sup X_0<\inf X_1$ proves that every point selects the same argument
as the nominal input. For example,
\[
 B=[1.5,2.25]\times[2.75,3.5],\qquad 2.25<2.75,
\]
contains $(2,3)$ and stays strictly below the tie line. On this example
the output range is $'''+('[1.5,2.25]' if kind=='min' else '[2.75,3.5]')+r'''$ and the constant
gradient is $'''+('(1,0)' if kind=='min' else '(0,1)')+r'''$.
These are elementary calculations for interpreting the selector; the
recorded application run did not form or verify this example box.
'''+end(key)

key='17_sqrt'
pieces[key]=begin(key,'Use the square-root script with the agreed application input $m=4$ and domain $[-10,10]$.')+r'''
\paragraph{Step 1: Identify the domain and smoothness boundary.}
For real arithmetic, $f(x)=\sqrt{x}$ requires $x\geq0$. At positive
inputs $f'(x)=1/(2\sqrt{x})$; the derivative is unbounded as $x$ tends
to zero from the right. Thus zero is defined but is not a C1 point.
The detector supplies $g(x)=x=0$ as the critical equation. The Newton
step below uses $g'(x)=1$, not the undefined derivative of $\sqrt{x}$
at zero.
'''+scalar_newton+r'''
\paragraph{Step 4: Verify each candidate and compute its output range.}
The negative candidate contains only negative inputs, so its outputs
are not real. For example, its midpoint $-201/40$ is negative. The
system returns defined outputs NO and region \texttt{UNSAFE}.

For $C_+=[1/20,10]$, every input is strictly positive. Monotonicity gives
\[
 [f](C_+)=[\sqrt{1/20},\sqrt{10}]
 \approx[0.2236067977,3.1622776602].
\]
The endpoint decimals are illustrative approximations. The exact
derivative range is
\[
 [f'](C_+)=\left[\frac1{2\sqrt{10}},\frac1{2\sqrt{1/20}}\right]
          =\left[\frac1{2\sqrt{10}},\sqrt5\right].
\]
This derivative is finite and continuous on the whole candidate.
There is no explicit branch, and all operation-domain checks pass.
The actual Verify result is defined outputs YES, C1 YES, nominal path
YES and region \texttt{CERTIFIED}. Therefore
\[
 \boxed{\mathcal V=[0.05,10],\qquad 4\in\mathcal V.}
\]
The original file input $16$ would not satisfy $m\in[-10,10]$; it is
not the nominal point used for this reported certificate.
'''+end(key)

# Retain the fully expanded absolute-value solution and update its evidence link.
key='10_absolute_value'
pieces[key]=(CASES/'absolute_value_worked.tex').read_text().replace('listings/case_study_runs/critical_operations/07_abs.json','listings/case_study_runs/uploaded_programs/10_absolute_value.json')

group=(CASES/'00_critical_operation_cases.tex').read_text()
for key in MAP:
    dst,title,label=MAP[key]
    piece=pieces[key]
    (CASES/(dst+'_worked.tex')).write_text(piece,encoding='utf-8')
    if key=='10_absolute_value':(CASES/'absolute_value_worked.tex').write_text(piece,encoding='utf-8')
    labelpos=group.find(r'\label{'+label+'}')
    if labelpos>=0:
        start=group.rfind(r'\subsubsection{',0,labelpos)
        stop=group.find(r'\subsubsection{',labelpos)
        if stop<0:stop=group.index(r'\end{document}',labelpos)
        group=group[:start]+piece+'\n'+group[stop:]
    else:
        group=group.replace(r'\end{document}',piece+'\n'+r'\end{document}')
    d=json.loads((UP/(key+'.json')).read_text())
    d.update(key=dst,title=title)
    (CRIT/(dst+'.json')).write_text(json.dumps(d,indent=2),encoding='utf-8')

# Replace summary rows for changed programs and add the two new division examples.
for key,(dst,title,label) in MAP.items():
    i=int(dst[:2]);d=json.loads((CRIT/(dst+'.json')).read_text());r=d['result']['newton_results'];c=d['result']['safe_region_results']
    safe=sum(a['verified_region']=='CERTIFIED' for a in d['result'].get('interval_verification',{}).get('boxes',[]))
    op=d['operation'].replace('%',r'\%')
    row=f'{i} & '+r'\texttt{'+op+'} & '+f"{len(r['R'])} & {len(r['U'])} & {len(c['candidate_boxes'])} & {safe} & "+r'\texttt{'+r['status']+r'}\\'
    pattern=re.compile(r'^'+str(i)+r' & .*$',re.M)
    if pattern.search(group):group=pattern.sub(lambda m:row,group,count=1)
    else:group=group.replace(r'\bottomrule\end{longtable}',row+'\n'+r'\bottomrule\end{longtable}')
group=group.replace('$27$ sources','$29$ sources')
marker=r'\begin{longtable}'
extra=r'''
\paragraph{Uploaded-program worked examples.}
The uploaded division, reciprocal, reciprocal-product, branch-boundary,
logarithm, absolute-value, minimum, maximum and square-root programs are
replayed on $[-10,10]$ for every input. Files without nominal input values
use the agreed value $2$ for unspecified inputs. The minimum and maximum
defaults $(2,3)$, branch example $(1,0.5)$ and absolute-value input $-2$
are retained. The square-root script's $16$ lies outside the domain, so
the agreed application input is $4$. Each worked solution distinguishes
the nominal input from the search-box midpoint, shows the interval
substitutions, and states the actual candidate/Verify outcome. Records
for these nine runs are in \path{listings/case_study_runs/uploaded_programs/}.
The reciprocal and reciprocal-product worked examples are appended to
this group, preserving the existing operation-example numbering.

'''
group=group.replace(marker,extra+marker,1)
(CASES/'00_critical_operation_cases.tex').write_text(group,encoding='utf-8')

def update_replay(out,filename,record_glob):
    records=[json.loads(p.read_text()) for p in sorted(out.glob(record_glob))]
    s=(REPO/'tmp/replay_three_cases.py').read_text()
    s=s.replace('ROOT = Path(__file__).resolve().parents[1]','ROOT = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path.cwd()')
    s=s.replace("OUT = Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/simultaneous_three')",'OUT = Path(__file__).resolve().parent')
    a=s.index('CASES = [');b=s.index('def main():',a)
    cases=[{k:v for k,v in d.items() if k in ['key','operation','title','source','nominal','domains','subdivisions','uploaded_filename']} for d in records]
    s=s[:a]+'CASES = '+repr(cases)+'\n\n'+s[b:];ast.parse(s)
    (out/filename).write_text(s,encoding='utf-8')

update_replay(CRIT,'replay_critical_cases.py','[0-9][0-9]_*.json')
update_replay(UP,'replay_uploaded_programs.py','[0-9][0-9]_*.json')
manifest=json.loads((CRIT/'manifest.json').read_text())
manifest['records']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in CRIT.glob('[0-9][0-9]_*.json')}
manifest['uploaded_input_provenance']={key:{'filename':key+'.py','sha256':hashlib.sha256((Path('E:/uploaded_python')/(key+'.py')).read_bytes()).hexdigest()} for key in MAP}
(CRIT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
uploaded_manifest={k:v for k,v in manifest.items() if k not in ['records','registry_operations','covered_operations']}
uploaded_manifest['records']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in UP.glob('[0-9][0-9]_*.json')}
(UP/'manifest.json').write_text(json.dumps(uploaded_manifest,indent=2),encoding='utf-8')

appendix=REPORT/'appendices/01_supporting_materials.tex'
s=appendix.read_text().replace('Group I comprises $27$ records','Group I comprises $29$ records').replace('one for every critical\nregistry operation, plus variable-base logarithm and scalar truth tests.','one for every critical\nregistry operation, plus variable-base logarithm, scalar truth tests,\nand the additional reciprocal and reciprocal-product programs.')
s=s.replace('It runs all $27$ sources','It runs all $29$ sources')
marker=r'\section{Reproducing the Case Studies}'
extra=r'''
The nine uploaded-program replays are additionally preserved in
\path{listings/case_study_runs/uploaded_programs/}. They retain the original
uploaded source text and the separately selected application inputs.
In particular, \path{17_sqrt.json} uses the agreed $x=4$ override rather
than the file assignment $x=16$, to keep the nominal input within the
requested domain $[-10,10]$. The uploaded-source hashes are included in
the manifest. These records supersede the earlier simplified Group I
programs for their corresponding worked examples.

'''
s=s.replace(marker,extra+marker)
s=s.replace('To replay Group I, use the self-contained script in its evidence directory:',r'''To replay only the nine uploaded programs, run the script beside their records:
\begin{verbatim}
python <uploaded-evidence>/replay_uploaded_programs.py <analysis-repository>
\end{verbatim}
To replay all of Group I, use the self-contained script in its evidence directory:''')
appendix.write_text(s,encoding='utf-8')
print('Updated nine worked examples, all Group I summary rows, 29-program replay, uploaded-source provenance and evidence appendix.')
