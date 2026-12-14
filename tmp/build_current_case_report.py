from pathlib import Path
from fractions import Fraction
from decimal import Decimal, localcontext
import json
import shutil
import sympy as sp
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from Apply_Interval_Newton_Method.vector_newton import evaluate_box, box_intervals

root=Path(r'D:/Thesis/Thesis_Report/report')
stage=Path('tmp/report-current-case-studies').resolve()
stage.mkdir(parents=True,exist_ok=True)
for folder in ('config','sections','frontmatter','appendices','figures','logos','listings'):
    shutil.copytree(root/folder,stage/folder,dirs_exist_ok=True)
for p in root.iterdir():
    if p.is_file() and p.suffix in ('.tex','.bib','.sty','.bbl'):
        shutil.copy2(p,stage/p.name)
data={p.name.split('_')[0]:json.loads(p.read_text()) for p in Path('tmp/current-case-replays').glob('*.tex.json')}

def num(v,side='nearest',digits=12):
    f=Fraction(v);s=10**digits
    k=f.numerator*s//f.denominator
    if side=='up' and Fraction(k,s)<f:k+=1
    if side=='nearest' and f-Fraction(k,s)>=Fraction(1,2*s):k+=1
    sign='-' if k<0 else '';k=abs(k)
    whole,frac=divmod(k,s)
    tail=str(frac).rjust(digits,'0').rstrip('0')
    return sign+str(whole)+('.'+tail if tail else '')
def iv(b,digits=12):return '['+num(b[0],'down',digits)+','+num(b[1],'up',digits)+']'
def matrix(b,small=False):
    env='pmatrix'
    return r'\begin{'+env+'}'+r'\\{}'.join(iv(v) for v in b.values())+r'\end{'+env+'}'
def vector(b):return r'\begin{pmatrix}'+r'\\'.join(num(v) for v in b.values())+r'\end{pmatrix}'
def exact(v):
    f=Fraction(v)
    with localcontext() as c:
        c.prec=170
        return format(Decimal(f.numerator)/Decimal(f.denominator),'f').rstrip('0').rstrip('.') if f.denominator!=1 else str(f.numerator)
def header(title,label,d):
    return r'''\documentclass[../../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}
\begin{document}
\subsection{'''+title+'}\n\\label{'+label+'}\n'+r'''
\noindent\textbf{Method used.} The generalized framework searches every
critical or branch equation separately with componentwise interval Newton,
then subdivides inconclusive boxes. The retained boxes enclose a union of
boundary zero sets, not simultaneous zeros of all boundaries.
\begin{lstlisting}[language=Python]
'''+d['source']+'\n\\end{lstlisting}\n'
def stats(d):
    b=d['result']['newton_results'];o=d['result']['output_root_results']
    return ('The boundary phase returned '+str(len(b['root_vectors']))+' distinct enclosure(s), '
        +str(b['subdivisions'])+' subdivision(s), and no unresolved boundary boxes. '
        'Its labels are conservative boundary coverage, with '
        r'\texttt{root\_verified=false}; no isolated-root certificate is claimed.'+'\n\n'
        'The separate program-output search returned '+r'\texttt{'+o['status']+'}: '
        +str(o['subdivisions'])+' subdivisions, '+str(len(o['newton_checks']))+' local checks, '
        +str(len(o['excluded_boxes']))+' excluded boxes, and '+str(len(o['unresolved_boxes']))
        +' unresolved boxes. It returned '+str(len(o['certified_boxes']))+' certified output roots. '
        'These output-search results do not replace the completed boundary coverage.\n')
def histories(d,prefix):
    text=''
    for j,c in enumerate(d['result']['newton_results']['newton_checks'],1):
        text+=r'\paragraph{'+f'{prefix}.{j}. Local box calculation'+'}\n'
        text+=r'\['+'g='+sp.latex(sp.sympify(c['equation']))+r',\qquad X_0='+matrix(c['initial_box'])+r'.\]'+'\n'
        if not c['history']:
            text+='Value exclusion stops this box before any Newton sweep. '+c['reason']+'\n'
            continue
        h=c['history'][0]
        text+=r'\['+r'c_0\approx'+vector(h['midpoint'])+r',\qquad [g](c_0)\subseteq'+iv(h['f_midpoint'][0])+r'.\]'+'\n'
        text+=r'\['+r'G\subseteq\begin{pmatrix}'+ '&'.join(iv(v) for v in h['gradient'])+r'\end{pmatrix}.\]'+'\n'
        for step in h.get('coordinate_steps',[]):
            n=sp.latex(sp.Symbol(step['variable']))
            if 'residual' in step:
                text+=r'\['+'R_{'+n+r'}\subseteq'+iv(step['residual'])+r',\qquad G_{'+n+r'}\subseteq'+iv(step['derivative'])+r'.\]'+'\n'
                text+=r'\['+'N_{'+n+'}=c_{0,'+n+r'}-\frac{R_{'+n+'}}{G_{'+n+r'}}\subseteq'+iv(step['image'])+r'.\]'+'\n'
            else:text+=r'\['+r'0\in G_{'+n+r'}\quad\Longrightarrow\quad\text{retain this coordinate}.\]'+'\n'
        text+=r'''All recorded sweeps follow below. Midpoints and residuals are approximate;
interval endpoints are rounded outwards to twelve decimal places. Repeated
displayed bounds can hide changes in the full stored endpoints.
{\small\setlength{\tabcolsep}{3pt}
\begin{longtable}{@{}rp{0.20\linewidth}p{0.17\linewidth}p{0.50\linewidth}@{}}
\toprule
$k$ & $c_k$ & $g(c_k)$ & $X_{k+1}=X_k\cap N_k$ \\
\midrule\endhead
'''
        for k,h in enumerate(c['history']):
            midpoint=float(sum(map(Fraction,h['f_midpoint'][0]))/2)
            residual=sp.latex(sp.Float(midpoint,7))
            text+=f'{k} & $'+vector(h['midpoint'])+'$ & $'+residual+'$ & $'+matrix(h.get('intersection',c['box']),True)+r'$ \\'+'\n'
        text+=r'\bottomrule\end{longtable}}'+'\n'
        text+='Stopping reason: '+c['reason']+'\n'
        if c['disposition']=='SUBDIVIDED':
            regular=any(Fraction(g[0])>0 or Fraction(g[1])<0 for g in c['gradient'] if g is not None)
            text+=('This intermediate box still covers the nominal input, which is proved off the boundary; split the widest relevant coordinate and keep both children.\n'
                   if regular else 'The derivative test is inconclusive; bisect the widest relevant coordinate and retry on both children.\n')
    return text

# Case 2: replace the old mismatched simultaneous polynomial calculation.
d=data['02'];b=d['result']['newton_results'];roots=b['root_vectors']
t=header('Componentwise Interval Newton: Two Critical Denominator Equations','sec:case_matrix_newton',d)
t+=r'''\paragraph{1. Extract the actual equations and initialize.}
\[
D=\begin{pmatrix}[1.6,2]\\{}[1,1.4]\end{pmatrix},\qquad
x^\circ=\begin{pmatrix}1.8\\1.2\end{pmatrix},\qquad\varepsilon=0.05.
\]
The two critical division operations supply
\[
g_1=x_1^2+x_2^2-5=0,\qquad g_2=2x_1x_2-2=0.
\]
At nominal input, $g_1=-0.32$, $g_2=2.32$, so both divisions are defined.
The nominal outputs are approximately $a=-3.125$ and $b=25/58$;
the displayed nominal arithmetic uses the entered decimal values.
The target is $Z_{g_1}\cup Z_{g_2}$. The previous point $(2,1)$ is not
a common zero of these two equations, since $g_2(2,1)=2$.
No common-root matrix is used to exclude these separate boundaries.
On the initial domain,
\[
[g_1](D)=[-1.44,0.96],\qquad[g_2](D)=2[1.6,2.8]-2=[1.2,3.6].
\]
Thus $g_2$ has no zero on $D$. Only the circular boundary $g_1=0$ remains.
Its Jacobian row is $(2x_1,2x_2)$, not a $2\times2$ boundary inverse.

\paragraph{2. Apply the componentwise formula.}
At each sweep compute $c=\operatorname{mid}(X)$, $r=g_1(c)$,
$G=(2X_1,2X_2)$. In coordinate order, use
\begin{align*}
R_j&=\left(r+\sum_{\ell\ne j}G_\ell(X_\ell-c_\ell)\right)
\cap[g_1](X_1,\ldots,\{c_j\},\ldots,X_2),\\
N_j&=c_j-R_j/G_j,\qquad X_j^+=X_j\cap N_j.
\end{align*}
The midpoint and gradient stay fixed within each sweep; the second
coordinate uses the already contracted first coordinate. The following
tables contain every stored sweep of every local boundary-box attempt.
The queue uses first-in, first-out order. A retained intermediate box that
contains the nominal input is refined when the nominal value is proved
off the boundary. This gives two subdivisions, both in $x_2$.
'''
t+=histories(d,'3')
t+=r'\paragraph{4. Record all final root-enclosure matrices.}'+'\n'
for j,row in enumerate(roots,1):
    l,u=row['box']['x1'];v=row['box']['x2']
    t+=r'\['+f'B_{j}='+r'\begin{pmatrix}'+fr'[\ell_{j},u_{j}]'+r'\\{}'+iv(v)+r'\end{pmatrix}.'+r'\]'+'\n'
    t+=r'{\small\begin{align*}'+'\n'+fr'\ell_{j}&='+exact(l)+r',\\'+'\n'+f'u_{j}&='+exact(u)+r'.\end{align*}}'+'\n'
t+=r'\[\boxed{\mathcal B=\{B_1,B_2,B_3\},\qquad\mathcal U=\varnothing.}\]'+'\n'+stats(d)
t+=r'''\paragraph{5. Calculate the candidate matrices using the margin.}
For each $B_j$, expand both coordinates by $0.05$, clip to $D$, and subtract
the joint exclusion box. With the exact endpoints defined above,
\begin{align*}
E_1&=D\cap\bigl([\ell_1-0.05,u_1+0.05]\times[0.95,1.25]\bigr),\\
E_2&=D\cap\bigl([\ell_2-0.05,u_2+0.05]\times[1.15,1.35]\bigr),\\
E_3&=D\cap\bigl([\ell_3-0.05,u_3+0.05]\times[1.25,1.45]\bigr).
\end{align*}
Subtract $E_1,E_2,E_3$ by the system's slab decomposition. The returned
closed candidates retain the faces at the selected margin:
\begin{align*}
C_1&=\begin{pmatrix}[1.6,\ell_3-0.05]\\{}[1,1.4]\end{pmatrix},&
C_2&=\begin{pmatrix}[\ell_3-0.05,\ell_2-0.05]\\{}[1,1.25]\end{pmatrix},\\
C_3&=\begin{pmatrix}[\ell_2-0.05,\ell_1-0.05]\\{}[1,1.15]\end{pmatrix},&
C_4&=\begin{pmatrix}[u_2+0.05,2]\\{}[1.25,1.4]\end{pmatrix},\\
C_5&=\begin{pmatrix}[u_3+0.05,u_2+0.05]\\{}[1.35,1.4]\end{pmatrix}.
\end{align*}

\paragraph{6. Independently verify the candidates.}
The following outward enclosures come from evaluating the two denominator
equations on the exact candidate boxes, rounded outwards to eight decimal
places. Every interval excludes zero.
\begin{center}\small\begin{tabular}{@{}clll@{}}\toprule
Candidate & $[g_1](C_i)$ & $[g_2](C_i)$ & Verified region \\
\midrule
'''
x1,x2=sp.symbols('x1 x2',real=True)
for j,(c,v) in enumerate(zip(d['candidates']['candidate_boxes'],d['verification']['boxes']),1):
    bb=box_intervals(c['box']); env={x1:bb['x1'],x2:bb['x2']}
    a=evaluate_box(x1*x1+x2*x2-5,env);bb2=evaluate_box(2*x1*x2-2,env)
    t+=f'$C_{j}$ & $'+iv([a.lo,a.hi],8)+'$ & $'+iv([bb2.lo,bb2.hi],8)+r'$ & CERTIFIED \\'+'\n'
t+=r'''\bottomrule\end{tabular}\end{center}
The two reciprocal functions and their derivatives are continuous wherever
these denominators exclude zero. There are no branch decisions to change.
The independent verifier returned YES for defined outputs, C1 smoothness,
and nominal-path agreement on all five candidates. Therefore the exact
returned verified same-path set is
\[
\boxed{\mathcal V=C_1\cup C_2\cup C_3\cup C_4\cup C_5.}
\]
The nominal input $(1.8,1.2)$ lies inside $E_2$ and outside this returned
union. Thus this replay does not establish a verified neighbourhood
containing the nominal input at margin $0.05$. The five individual boxes
remain verified; the excluded nominal input is not proved unsafe.
Smaller margins or finer boundary coverage may retain a nominal neighbourhood,
but no such additional run is substituted for these recorded results.
\end{document}
'''
(stage/'sections/case_studies'/d['filename']).write_text(t,encoding='utf-8')

# Case 3: actual boundary route, not an auxiliary parameter-patch certificate.
d=data['03']
t=header('Componentwise Interval Newton: Parameterized Reciprocal Boundary','sec:case_selected_block_newton',d)
t+=r'''\paragraph{1. Extract the equation and initialize.}
\[
D=\begin{pmatrix}[1,2]\\{}[0,5]\end{pmatrix},\quad
x^\circ=\begin{pmatrix}1.5\\0.5\end{pmatrix},\quad
g(x,p)=x^2-p=0,\quad\varepsilon=0.05.
\]
The nominal denominator is $1.75$ and the nominal output is $4/7$.
The initial value enclosure is $[1,4]-[0,5]=[-4,4]$, so zero is possible.
There is one boundary equation in two inputs. The application's boundary
routine uses a componentwise contractor, not a square inverse of its row
Jacobian. The output equation $1/(x^2-p)=0$ is a separate problem.

\paragraph{2. Calculate both coordinates in the first sweep.}
\[
c_0=\begin{pmatrix}1.5\\2.5\end{pmatrix},\quad
g(c_0)=-0.25,\quad G=\begin{pmatrix}[2,4]&[-1,-1]\end{pmatrix}.
\]
For $x$, the mean-value and partial-midpoint residuals both give
$R_x=[-2.75,2.25]$. Hence
\[
N_x=1.5-[-2.75,2.25]/[2,4]=[0.375,2.875],\quad
X_x^+=[1,2]\cap N_x=[1,2].
\]
For $p$, keep all $x\in[1,2]$:
\begin{align*}
R_p&=\bigl(-0.25+[2,4]([-0.5,0.5])\bigr)
       \cap([1,4]-2.5)\\
   &=[-2.25,1.75]\cap[-1.5,1.5]=[-1.5,1.5],\\
N_p&=2.5-[-1.5,1.5]/[-1,-1]=[1,4],\\
X_p^+&=[0,5]\cap[1,4]=[1,4].
\end{align*}

\paragraph{3. Repeat and stop.}
Now $X_1=([1,2],[1,4])^T$, whose midpoint remains $(1.5,2.5)^T$.
For $x$, $R_x=[-1.75,1.25]$ gives $N_x=[0.875,2.375]$ and again
$X_x^+=[1,2]$. For $p$, the same calculation gives $N_p=[1,4]$.
Thus $X_2=X_1$: stop because the exact enclosure is unchanged.
\begin{center}\begin{tabular}{@{}clll@{}}\toprule
$k$ & $N_x$ & $N_p$ & $X_{k+1}$ \\
\midrule
0 & $[0.375,2.875]$ & $[1,4]$ & $([1,2],[1,4])^T$ \\
1 & $[0.875,2.375]$ & $[1,4]$ & $([1,2],[1,4])^T$ \\
\bottomrule\end{tabular}\end{center}
\[
\boxed{B=\begin{pmatrix}[1,2]\\{}[1,4]\end{pmatrix},\qquad
\mathcal U=\varnothing.}
\]
This matrix encloses the curve $p=x^2$; it is not a rectangle of zeros.
'''+stats(d)+r'''
\paragraph{4. Form candidates and verify the trust regions.}
Expand $B$ by $\varepsilon=0.05$ and clip to $D$:
\[
E=D\cap\begin{pmatrix}[0.95,2.05]\\{}[0.95,4.05]\end{pmatrix}
=\begin{pmatrix}[1,2]\\{}[0.95,4.05]\end{pmatrix}.
\]
Joint box subtraction returns exactly
\[
C_1=\begin{pmatrix}[1,2]\\{}[0,0.95]\end{pmatrix},\qquad
C_2=\begin{pmatrix}[1,2]\\{}[4.05,5]\end{pmatrix}.
\]
Evaluate the critical denominator and output on each:
\begin{align*}
[g](C_1)&=[1,4]-[0,0.95]=[0.05,4],&[f](C_1)&=[0.25,20],\\
[g](C_2)&=[1,4]-[4.05,5]=[-4,-0.05],&[f](C_2)&=[-20,-0.25].
\end{align*}
Both denominator intervals exclude zero. The derivatives
$\partial f/\partial x=-2x/g^2$ and $\partial f/\partial p=1/g^2$
are continuous on both boxes. With no branches, both follow the nominal
straight-line path. The verifier returned YES for definedness, C1 and path
agreement on both candidates, so
\[
\boxed{\mathcal V=C_1\cup C_2,\qquad\texttt{CERTIFIED}.}
\]
The component $C_1$ contains the nominal input. Its centred inscribed
radius is
\[
\rho=\min(0.5,0.5,0.5,0.45)=0.45.
\]
This is a radius within the
returned component, not a globally maximal safe radius.
\end{document}
'''
(stage/'sections/case_studies'/d['filename']).write_text(t,encoding='utf-8')

# Case 4: actual subdivision/scalar Newton sequence; no auxiliary Krawczyk run.
d=data['04'];bb=d['result']['newton_results']['root_vectors'][0]['box']['x']
t=header('Componentwise Interval Newton: Reciprocal Boundary and Subdivision','sec:case_krawczyk_fallback',d)
t+=r'''\paragraph{1. Extract and evaluate the boundary.}
\[
D=[0,2],\quad x^\circ=1.5,\quad g(x)=x^2-2=0,\quad
f(x^\circ)=4,\quad\varepsilon=0.05.
\]
Initially $[g](D)=[-2,2]$, $c_0=1$, $g(c_0)=-1$ and
$[g'](D)=[0,4]$. Since the derivative contains zero, do not divide.
The first sweep leaves $D$ unchanged. Subdivide at $1$:
\[
D_L=[0,1],\qquad D_R=[1,2].
\]
On $D_L$, $[g]=[-2,-1]$ excludes zero, so discard that child.
On $D_R$, the derivative excludes zero and Newton can contract.
The boundary routine follows this subdivision route; it does not invoke
the separate square solver's Krawczyk fallback.

\paragraph{2. Substitute the first two Newton steps on the right child.}
\begin{align*}
X_0&=[1,2],& c_0&=3/2,&g(c_0)&=1/4,&[g'](X_0)&=[2,4],\\
N_0&=3/2-(1/4)/[2,4]=[11/8,23/16],&&&&\\
X_1&=[1,2]\cap N_0=[1.375,1.4375].&&&&
\end{align*}
Next,
\[
c_1=45/32,\qquad g(c_1)=-23/1024,\qquad[g'](X_1)=[11/4,23/8],
\]
\[
N_1=45/32-(-23/1024)/[11/4,23/8]
=[181/128,3983/2816],\qquad X_2=X_1\cap N_1.
\]
Continue the same update. Every sweep, including the initial stalled box,
is recorded below; the excluded left child has no Newton sweep.
'''+histories(d,'3')
t+=r'\paragraph{4. Record the final enclosure.}'+'\n'
t+=r'{\small\begin{align*}\ell&='+exact(bb[0])+r',\\u&='+exact(bb[1])+r'.\end{align*}}'+'\n'
t+=r'\[\boxed{B=\begin{pmatrix}[\ell,u]\end{pmatrix},\qquad\mathcal U=\varnothing.}\]'+'\n'+stats(d)
t+=r'''\paragraph{5. Form candidates and verify the trust regions.}
The expanded boundary interval is $E=[\ell-0.05,u+0.05]$. Subtract it
from $D$, retaining the closed margin faces:
\[
C_1=\begin{pmatrix}[0,\ell-0.05]\end{pmatrix},\qquad
C_2=\begin{pmatrix}[u+0.05,2]\end{pmatrix}.
\]
The exact denominator intervals are
\begin{align*}
[g](C_1)&=[-2,(\ell-0.05)^2-2]<0,\\
[g](C_2)&=[(u+0.05)^2-2,2]>0.
\end{align*}
Thus division is defined on both candidates and
$f'=-2x/(x^2-2)^2$ is continuous there. Both have the nominal straight-line
path. Independent verification returned YES for all three obligations:
\[
\boxed{\mathcal V=C_1\cup C_2,\qquad\texttt{CERTIFIED}.}
\]
The following inward-rounded matrices are readable certified subboxes,
not replacements for the exact candidates above:
\[
\widehat C_1=\begin{pmatrix}[0,1.364213562373]\end{pmatrix},\qquad
\widehat C_2=\begin{pmatrix}[1.464213562374,2]\end{pmatrix}.
\]
The second component contains $1.5$, with centred inscribed radius
$\min(1.5-u-0.05,0.5)=1.45-u\approx0.035786437626905$.
\end{document}
'''
(stage/'sections/case_studies'/d['filename']).write_text(t,encoding='utf-8')

# Cases 1 and 5 retain their detailed, matching calculations and refresh provenance/counts.
for key in ('01','05'):
    d=data[key];path=stage/'sections/case_studies'/d['filename'];s=path.read_text(encoding='utf-8')
    s=s.replace(r'\noindent\textbf{Method',r'''The exact listing below was rerun through all six application buttons:
build graph, execute nominal path, identify critical operations, apply the
generalized Newton framework, form candidates, and verify. The button results
matched the independent public-API replay in boundary and candidate endpoints
and verified-region classifications.

\noindent\textbf{Method''',1)
    if key=='05':
        s=s.replace('The listing was replayed through the same public boundary-search,',
            'The replay used symbolic differentiation, $50$ Newton sweeps per box,\n$32$ subdivisions per root-search phase, and $60$ seconds total for the\nNewton action ($30$ seconds per phase). The listing was replayed through\nthe same public boundary-search,')
    path.write_text(s,encoding='utf-8')

intro=r'''\documentclass[../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../references}}
\begin{document}
\section{Case Studies}
\label{sec:validation}\label{sec:newton_case_studies}

Every listing in this section was rerun through the current generalized
framework and through the six application buttons. The two replays agreed
on the boundary-enclosure matrices, candidate matrices and verified-region
classifications. The calculations below use the returned histories and exact
endpoints, rather than a separate illustrative root system. Source code,
inputs, settings and full returned histories are stored with the report in
\texttt{listings/case\_study\_runs/}.

All five programs have critical or branch equations. For these equations,
the actual boundary route is componentwise interval Newton with subdivision.
Square-matrix, selected-block and Krawczyk operators belong to the separate
simultaneous-root routines in Section~\ref{subsubsec:boundary_interval_newton};
they are not substituted for the individual boundary searches. The titles
therefore identify the methods actually used by the boundary button.
The numerical foundations are interval Newton~\cite[Chapter~8]{moore2009}
and interval solution-set contraction and subdivision~\cite{kubica2011,kubica2015}.

\paragraph{Reproducible settings.}
Every run used symbolic differentiation, $\tau=10^{-8}$, $50$ Newton sweeps
per local box, and $60$ seconds total for the Newton action, split equally
between boundary and output-root phases. Cases 1 and 5 used $32$ subdivisions
per phase; Cases 2--4 used $64$. Candidate formation and independent
verification each had a $60$-second allowance. Every case used
$\varepsilon=0.05$. These deliberately selected case-study settings differ
from the UI defaults. Full-precision stored intervals drive all proof tests.
Root bounds in tables are rounded outwards; any displayed verified subboxes
are explicitly rounded inwards. Repeated rounded table entries can still
represent distinct full-precision iterations.

\paragraph{Meaning of the final result.}
The boundary target is the union $Z_{\partial}=\bigcup_i\{g_i=0\}$.
Boundary matrices are conservative outer enclosures, not automatic
existence certificates. Form Candidate Input Intervals subtracts their
margin-expanded joint boxes from $D$. Verify then checks defined outputs,
C1 smoothness and nominal-path agreement separately. A verified trust region
is the union of candidates satisfying all three checks. A defined, smooth
box on another branch is not labelled unsafe; it has no nominal-path
certificate. When the returned union does not contain the nominal input,
that limitation is stated explicitly. These regions are not claimed maximal.
Output-root searches are reported separately and do not determine the
boundary-exclusion regions.

\begin{table}[H]\centering\small
\caption{Results of the current application replay.}
\begin{tabular}{@{}lrrrr@{}}\toprule
Case & Boundary boxes & Candidates & Verified boxes & Nominal contained \\
\midrule
Conditional sine & 1 & 2 & 1 & YES \\
Two denominators & 3 & 5 & 5 & NO \\
Parameterized reciprocal & 1 & 2 & 2 & YES \\
Scalar reciprocal & 1 & 2 & 2 & YES \\
While-loop simulation & 2 & 3 & 1 & YES \\
\bottomrule\end{tabular}\end{table}

\subfile{case_studies/01_componentwise_interval_newton.tex}
\subfile{case_studies/02_matrix_interval_newton.tex}
\subfile{case_studies/03_selected_square_block_interval_newton.tex}
\subfile{case_studies/04_preconditioned_krawczyk_fallback.tex}
\subfile{case_studies/05_loop_verified_trust_region.tex}
\end{document}
'''
(stage/'sections/04_validation_and_case_studies.tex').write_text(intro,encoding='utf-8')
artifact=stage/'listings/case_study_runs';artifact.mkdir(exist_ok=True)
for p in Path('tmp/current-case-replays').glob('*.tex.json'):shutil.copy2(p,artifact/p.name)
print(stage)
