from pathlib import Path
from fractions import Fraction as Q
import json
import shutil
import sympy as sp

root=Path(r'D:/Thesis/Thesis_Report/report')
stage=Path('tmp/report-extended-methods').resolve();stage.mkdir(parents=True,exist_ok=True)
for folder in ('config','sections','frontmatter','appendices','figures','logos','listings'):
    shutil.copytree(root/folder,stage/folder,dirs_exist_ok=True)
for p in root.iterdir():
    if p.is_file() and p.suffix in ('.tex','.bib','.sty','.bbl'):shutil.copy2(p,stage/p.name)
replays=Path('tmp/additional-method-replays')
def load(key,mode='symbolic'):return json.loads((replays/(key+'_'+mode+'.json')).read_text())
def num(v,side='nearest',digits=12):
    f=Q(v);s=10**digits;k=f.numerator*s//f.denominator
    if side=='up' and Q(k,s)<f:k+=1
    if side=='nearest' and f-Q(k,s)>=Q(1,2*s):k+=1
    sign='-' if k<0 else '';k=abs(k);a,b=divmod(k,s);tail=str(b).rjust(digits,'0').rstrip('0')
    return sign+str(a)+('.'+tail if tail else '')
def iv(b):return '['+num(b[0],'down')+','+num(b[1],'up')+']'
def mat(rows):return r'\begin{pmatrix}'+r'\\{}'.join('&'.join(row) for row in rows)+r'\end{pmatrix}'
def box(b):return mat([[iv(v)] for v in b.values()])
def scalar(v):return sp.latex(sp.Rational(v))
def approximate(v):return sp.latex(sp.Float(float(Q(v)),7))
def point(b):return mat([[num(v)] for v in b.values()])
def header(key,title,label):
    d=load(key)
    return r'''\documentclass[../../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}
\begin{document}
\subsection{'''+title+'}\n\\label{'+label+'}\n'+r'''
The following listing was run through the application with Symbolic
Differentiation, Forward Mode AD and Reverse Mode AD. It retains a real
branch operation, whose switching equation is searched separately from
the simultaneous program-output equations.
\begin{lstlisting}[language=Python]
'''+d['source']+'\n\\end{lstlisting}\n'
def backend_table(key):
    text=r'''\paragraph{Derivative-backend replay.}
The initial Jacobian matrices and the final output-root matrices were
identical across these three runs. This is a result for this example,
not an assumption made by the solver.
\begin{center}\small\begin{tabular}{@{}lll@{}}\toprule
Derivative selection & Output-root result & Recorded operator steps\\
\midrule
'''
    base=load(key)['result']['output_root_results']
    for mode,label in [('symbolic','Symbolic differentiation'),('forward','Forward Mode AD'),('reverse','Reverse Mode AD')]:
        d=load(key,mode);o=d['result']['output_root_results']
        assert [c['box'] for c in o['certified_boxes']]==[c['box'] for c in base['certified_boxes']]
        assert o['status']==base['status']
        text+=label+r' & \texttt{'+o['status'].replace('_',r'\_')+'} & '+str(sum(len(c['history']) for c in o['newton_checks']))+r'\\'+'\n'
    return text+r'\bottomrule\end{tabular}\end{center}'+'\n'
def history_tables(key):
    d=load(key);text=''
    for j,c in enumerate(d['result']['output_root_results']['newton_checks'],1):
        text+=r'\paragraph{Recorded local attempt '+str(j)+'.}'+'\n'
        recorded=c['history'][0]['box'] if c['history'] else c['box']
        text+='The first stored operator box (after any preparatory row contractions),\nor the reported box when there is no recorded update, is\n'
        text+=r'\[X_{\mathrm{recorded}}='+box(recorded)+r'.\]'+'\n'
        if not c['history']:
            text+='No Newton/Krawczyk update was recorded. '+c['reason']+'\n';continue
        text+=r'''Midpoints and point residuals below are approximate; non-point
residuals and interval endpoints are displayed outwards. The next update
uses the full stored intervals, not these rounded displays.
\begin{center}\small\begin{tabular}{@{}rll@{}}\toprule
$k$ & Midpoint / dependent midpoint & Evaluated residual\\
\midrule
'''
        for k,h in enumerate(c['history']):
            residual=mat([[approximate(v[0]) if v[0]==v[1] else iv(v)] for v in h.get('f_midpoint',[])])
            text+=str(k)+' & $'+point(h.get('midpoint',{}))+'$ & $'+residual+r'$\\'+'\n'
        text+=r'\bottomrule\end{tabular}\end{center}'+'\n'
        text+=r'''{\small\setlength{\tabcolsep}{3pt}
\begin{longtable}{@{}rlp{0.38\linewidth}p{0.38\linewidth}@{}}\toprule
$k$ & Operator & Image $N_k$ or $K_k$ & Intersection $X_{k+1}$\\
\midrule\endhead
'''
        for k,h in enumerate(c['history']):
            operator='Krawczyk' if h.get('operator')=='KRAWCZYK' else 'Newton'
            text+=str(k)+' & '+operator+' & $'+box(h.get('newton_box',{}))+'$ & $'+box(h.get('intersection',c['box']))+r'$\\'+'\n'
        text+=r'\bottomrule\end{longtable}}'+'\nStopping reason: '+c['reason']+'\n'
    return text
def trust(key,guard,bound,decision):
    d=load(key);b=d['result']['boundary_coverage_results']
    assert not b['incomplete'] and not b['root_vectors']
    assert len(d['candidates']['candidate_boxes'])==1
    assert d['verification']['boxes'][0]['verified_region']=='CERTIFIED'
    return r'''\paragraph{Verified Trust Region: boundary exclusion and independent verification.}
The recorded branch boundary is $'''+guard+r'''=0$. On $D$,
\[
['''+guard+'](D)='+bound+r''',\qquad\text{recorded branch: }'''+decision+r'''.
\]
Zero is excluded, so the boundary phase returns no boundary box:
$\mathcal B=\varnothing$, $\mathcal U=\varnothing$. There is no
margin-expanded boundary box to subtract, even with $\varepsilon=0.05$.
Thus Form Candidate Input Intervals returns the entire domain, $C=D$.
Independent verification proves defined outputs, C1 arithmetic and the
nominal branch throughout this box, returning YES for all three checks.
Consequently,
\[
\boxed{\mathcal V=C=D='''+box(d['candidates']['candidate_boxes'][0]['box'])+r''',\quad\texttt{CERTIFIED}.}
\]
The nominal input is contained in this region. Program output zeros are
included: an output zero is not a critical-operation or switching boundary.
'''

# 1.4.6: a genuine square output system on a fixed, verified branch.
t=header('06','Matrix Interval Newton: Two Simultaneous Output Equations','sec:case_added_matrix')
t+=r'''\paragraph{1. Initialize and distinguish the two searches.}
\[
D=\begin{pmatrix}[1.6,2]\\{}[1,1.4]\end{pmatrix},\qquad
x^\circ=\begin{pmatrix}1.8\\1.2\end{pmatrix}.
\]
The branch boundary is $g=x+y=0$. Its value interval is $[2.6,3.4]$,
so the branch remains true. On that recorded branch, the simultaneous
output-root problem is
\[
F(x,y)=\begin{pmatrix}x^2+y^2-5\\xy-2\end{pmatrix}=0.
\]
There are two equations and two inputs, so the output solver uses matrix
Interval Newton~\cite[Chapter~8]{moore2009}. These output equations differ
from the critical denominator equations in Case~\ref{sec:case_matrix_newton}.

\paragraph{2. Calculate the Jacobian by all three derivative methods.}
Symbolic differentiation gives
\[
J_F(x,y)=\begin{pmatrix}2x&2y\\y&x\end{pmatrix}.
\]
Forward Mode AD with seeds $(\dot x,\dot y)=(1,0)$ returns the first
column $(2X,Y)^T$; seed $(0,1)$ returns $(2Y,X)^T$.
Reverse Mode AD seeds $\bar f_1=1$ for the first row and $\bar f_2=1$
for the second. The local square and multiplication rules give rows
$(2X,2Y)$ and $(Y,X)$. The actual initial enclosure is therefore
\[
J_0=\begin{pmatrix}[3.2,4]&[2,2.8]\\{}[1,1.4]&[1.6,2]\end{pmatrix}
\]
under every derivative selection.

\paragraph{3. Substitute the first matrix Newton calculation.}
\[
c_0=\begin{pmatrix}1.8\\1.2\end{pmatrix},\quad
F(c_0)=\begin{pmatrix}-0.32\\0.16\end{pmatrix},\quad
\Delta_0=[3.2,4][1.6,2]-[2,2.8][1,1.4]=[1.2,6].
\]
The determinant excludes zero. The verified inverse enclosure is
\[
V_0=\frac1{[1.2,6]}
\begin{pmatrix}[1.6,2]&[-2.8,-2]\\{}[-1.4,-1]&[3.2,4]\end{pmatrix}
=\begin{pmatrix}[4/15,5/3]&[-7/3,-1/3]\\{}[-7/6,-1/6]&[8/15,10/3]\end{pmatrix}.
\]
Multiply and subtract:
\[
V_0F(c_0)=\begin{pmatrix}[-68/75,-52/375]\\{}[52/375,68/75]\end{pmatrix},
\]
\[
N_0=c_0-V_0F(c_0)=\begin{pmatrix}[727/375,203/75]\\{}[22/75,398/375]\end{pmatrix},
\]
\[
X_1=D\cap N_0=\begin{pmatrix}[727/375,2]\\{}[1,398/375]\end{pmatrix}.
\]
The first image is not contained in $D$. The solver instead establishes
an exact projected point root:
\[
z=\operatorname{proj}_{D}(\operatorname{mid}(N_0))=
\begin{pmatrix}2\\1\end{pmatrix},\qquad F(z)=\begin{pmatrix}0\\0\end{pmatrix}.
\]
Together with verified regularity, this proves a unique root in $D$.
The stored certificate is \texttt{EXACT\_PROJECTED\_ROOT}. Continue refining
the certified enclosure until its width meets $\tau=10^{-8}$.
'''+history_tables('06')+r'''
\paragraph{4. Record the final root-enclosure matrix.}
After four updates the stored maximum width is approximately
$4.153\times10^{-13}$. The final outward display is
\[
\boxed{R\subseteq\begin{pmatrix}[1.999999999999,2]\\{}[1,1.000000000001]\end{pmatrix},
\qquad\texttt{VERIFIED\_ROOT}.}
\]
The actual exact root is $(2,1)^T$. The displayed matrix encloses the
full stored root box; its rounded endpoints are not reused in verification.
'''+backend_table('06')+trust('06','x+y','[2.6,3.4]',r'\mathrm{true}')+r'\end{document}'
(stage/'sections/case_studies/06_matrix_output_roots.tex').write_text(t,encoding='utf-8')

# 1.4.7: rectangular output problem with a uniform parameter certificate.
t=header('07','Selected Square-Block Interval Newton: A Verified Parameter Patch','sec:case_added_patch')
t+=r'''\paragraph{1. Extract the boundary and output equation.}
\[
D=\begin{pmatrix}[1,2]\\{}[0,5]\end{pmatrix},\qquad
x^\circ=\begin{pmatrix}1.5\\0.5\end{pmatrix},\qquad F(x,p)=x^2-p=0.
\]
The branch boundary $x=0$ is outside $D$. The output problem has $q=1<n=2$.
It therefore uses a square dependent-variable block while retaining an
interval parameter~\cite{kubica2011,kubica2015}.

\paragraph{2. Obtain the same interval Jacobian by three routes.}
Symbolically, $F_x=2x$, $F_p=-1$. Forward seeds $(1,0)$ and $(0,1)$ give
$[2,4]$ and $[-1,-1]$. Reverse accumulation from $\bar F=1$ gives
$\bar x=2X$ and $\bar p=-1$. Hence every backend returns
\[
J_F(D)=\begin{pmatrix}[2,4]&[-1,-1]\end{pmatrix}.
\]

\paragraph{3. Perform the componentwise row preparation.}
With $c=(1.5,2.5)^T$, $F(c)=-0.25$, the $x$ residual is
$R_x=[-2.75,2.25]$. Thus $N_x=[0.375,2.875]$ and $X_x^+=[1,2]$.
For $p$, the mean-value residual and direct residual intersect to
$R_p=[-1.5,1.5]$, giving
\[
N_p=2.5-[-1.5,1.5]/[-1,-1]=[1,4],\qquad X_p^+=[1,4].
\]

\paragraph{4. Select and verify the square block.}
The zero-width, nonzero $p$ column is selected as the dependent block.
Keep $x\in P=[1,2]$ as an interval parameter and let $Y=[1,4]$ denote $p$.
\begin{align*}
c_Y&=2.5,&J_Y&=[-1,-1],&V_Y&=[-1,-1],\\
r_P&=[F](P,c_Y)=[1,4]-2.5=[-1.5,1.5],\\
N_Y&=c_Y-V_Yr_P=2.5-[-1,-1][-1.5,1.5]=[1,4]\subseteq Y.
\end{align*}
The block is regular and inclusion holds uniformly for all $x\in[1,2]$.
The solver returns \texttt{PARAMETRIC\_NEWTON\_INCLUSION}: each parameter
value has exactly one dependent value $p=x^2$ in $Y$.
'''+history_tables('07')+r'''
\paragraph{5. Record the final root-patch enclosure.}
\[
\boxed{R=\begin{pmatrix}[1,2]\\{}[1,4]\end{pmatrix},\qquad\texttt{VERIFIED\_PATCH}.}
\]
This rectangle encloses a curve of solutions. It is not a unique full
input vector and its interior points need not be roots. The certified
patch is stored immediately; free parameter widths need not reach $\tau$.
'''+backend_table('07')+trust('07','x','[1,2]',r'\mathrm{true}')+r'\end{document}'
(stage/'sections/case_studies/07_verified_parameter_patch.tex').write_text(t,encoding='utf-8')

# 1.4.8: a compatible overdetermined system, then an inconsistent variant.
t=header('08','Overdetermined Interval Newton: Full-System Compatibility','sec:case_added_overdetermined')
t+=r'''\paragraph{1. Initialize and select the simultaneous system.}
\[
D=[1,2],\quad x^\circ=1.5,\qquad
F(x)=\begin{pmatrix}x^2-2\\2(x^2-2)\end{pmatrix}=0.
\]
The branch $x>0$ is fixed on $D$. Two output equations and one input give
$q=2>n=1$. The system selects one equation for Newton contraction and
retains the other for full-system compatibility verification.
\[
J_F(D)=\begin{pmatrix}[2,4]\\{}[4,8]\end{pmatrix}.
\]
Symbolic differentiation gives $(2x,4x)^T$. Forward Mode AD propagates
$\dot x=1$ through $g=x^2-2$ and $2g$. Reverse Mode AD seeds each output
in turn; the second output multiplies the $g$ adjoint by $2$. Both return
the same initial Jacobian as the symbolic backend.

\paragraph{2. Contract each row before selecting the square subsystem.}
The first row gives
\[
c=3/2,\quad f_1(c)=1/4,\quad
X_1=[1,2]\cap\left(3/2-\frac{1/4}{[2,4]}\right)=[11/8,23/16].
\]
For the second row, $c=45/32$, $f_2(c)=-23/512$ and
$[f_2'](X_1)=[11/2,23/4]$, so
\[
X_2=X_1\cap\left(\frac{45}{32}-\frac{-23/512}{[11/2,23/4]}\right)
=\left[\frac{181}{128},\frac{3983}{2816}\right].
\]

\paragraph{3. Verify the selected subsystem and the remaining equation.}
The first row is selected. Its derivative interval $2X_2$ excludes zero.
The next Newton calculation is
\[
c=\operatorname{mid}(X_2),\quad
N=c-\frac{c^2-2}{2X_2}\subseteq X_2.
\]
The omitted equation has the exact identity $f_2=2f_1$. Thus every root
of the verified subsystem is also a root of the full system. The returned
certificate is \texttt{SUBSYSTEM\_WITH\_}\allowbreak\texttt{EXACT\_IDENTITIES}; this additional
step is essential for an overdetermined problem~\cite{duff2022}.
'''+history_tables('08')+r'''
\paragraph{4. Record the final common-root enclosure.}
\[
\boxed{R\subseteq\begin{pmatrix}[1.414213559294,1.414213565948]\end{pmatrix},
\quad\texttt{VERIFIED\_ROOT}.}
\]
The common root is $\sqrt2$. The full stored width is approximately
$6.653\times10^{-9}<\tau$; the exact-identity certificate, not small
width alone, establishes the common root.
'''+backend_table('08')+r'''
\paragraph{5. Inconsistent variant: do not certify a subsystem root.}
Change only the true-branch second return value from $2g$ to $g+1$:
\begin{lstlisting}[language=Python]
'''+load('08b')['source']+r'''
\end{lstlisting}
Now $f_2-f_1=1$, so no common root can exist. In the actual replay,
the first componentwise row contracts to $[11/8,23/16]$, and the second
row then gives
\[
[f_2]([11/8,23/16])=[57/64,273/256],\qquad 0\notin[f_2](X).
\]
The common-root box is excluded: $R=\varnothing$ and
\texttt{NO\_ROOT} under every derivative selection. No subsystem
certificate is promoted to a full-system certificate.
'''+trust('08','x','[1,2]',r'\mathrm{true}')+r'''
The inconsistent variant has this same verified input region: inconsistent
output-zero equations do not make a defined, smooth simulation unsafe.
\end{document}
'''
(stage/'sections/case_studies/08_overdetermined_compatibility.tex').write_text(t,encoding='utf-8')

# 1.4.9: actual automatic fallback, not an auxiliary call on a denominator.
t=header('09','Preconditioned Krawczyk Fallback: Contraction Then Certification','sec:case_added_krawczyk')
t+=r'''\paragraph{1. Extract and differentiate the recorded output.}
\[
D=[0,2],\qquad x^\circ=1.5,\qquad F(x)=x^2-2=0.
\]
The branch boundary is $x+1=0$, outside $D$. The output is smooth on
the whole domain. Symbolic differentiation gives $F'=2x$; forward
propagation through $x^2$ gives $2X\dot x$; reverse propagation from
$\bar F=1$ gives $\bar x=2X$. All three produce $J_0=[0,4]$.

\paragraph{2. Apply the automatic Krawczyk fallback.}
Because $0\in J_0$, interval inversion is unavailable. The midpoint
Jacobian is $2$, so the fallback can form the point preconditioner:
\[
c_0=1,\quad F(c_0)=-1,\quad C=1/2,\quad
E=1-CJ_0=[-1,1],\quad\eta=1.
\]
\begin{align*}
K_0&=c_0-CF(c_0)+E(X_0-c_0)\\
&=1-\tfrac12(-1)+[-1,1][-1,1]=[0.5,2.5],\\
X_1&=[0,2]\cap[0.5,2.5]=[0.5,2].
\end{align*}
This contracts the root box but does not yet prove existence:
$K_0\not\subseteq X_0$ and $\eta$ is not less than $1$.

\paragraph{3. Retry Interval Newton on the contracted box.}
\[
c_1=5/4,\quad F(c_1)=-7/16,\quad J_1=[1,4],\quad V_1=[1/4,1],
\]
\[
N_1=5/4-[1/4,1](-7/16)=[87/64,27/16]\subseteq[0.5,2].
\]
Regularity and Newton inclusion now certify a unique root. The stored
certificate is \texttt{NEWTON\_INCLUSION}; the earlier Krawczyk update
was root-preserving contraction~\cite{moore2009,neumaier1990}.
Continue refining the certified enclosure.
'''+history_tables('09')+r'''
\paragraph{4. Record the final root matrix and stopping test.}
After one Krawczyk step and four Newton steps,
\[
\boxed{R\subseteq\begin{pmatrix}[1.414213562338,1.414213562412]\end{pmatrix},
\quad\texttt{VERIFIED\_ROOT}.}
\]
Its stored width is approximately $7.232\times10^{-11}<10^{-8}$.
The full execution took this fallback path under all three derivative
selections; it was not a separate lower-level demonstration.
'''+backend_table('09')+trust('09','x+1','[1,3]',r'\mathrm{true}')+r'\end{document}'
(stage/'sections/case_studies/09_automatic_krawczyk_fallback.tex').write_text(t,encoding='utf-8')

# 1.4.10: a small-budget singular example illustrating unresolved preservation.
t=header('10','A Singular Output Root: Contraction Without Certification','sec:case_added_singular')
t+=r'''\paragraph{1. Choose an explicit short search budget.}
\[
D=[-1,1],\quad x^\circ=0.5,\quad F(x)=x^2,\quad
\tau=10^{-8},\quad L=3,\quad S_{\max}=2.
\]
This case deliberately allows only three local operator steps per box
and two output-search subdivisions. The other settings remain $T=60$
seconds and $\varepsilon=0.05$. Symbolic, forward and reverse differentiation
all return $J_0=[-2,2]$.

\paragraph{2. Detect failure of the initial inverse and preconditioner.}
At $c_0=0$, $F(c_0)=0$ but $\operatorname{mid}(J_0)=0$. Both the verified
inverse and the Krawczyk point preconditioner fail. The exact point zero
does not pass this solver's regular-Jacobian certificate. Subdivide at $0$.

\paragraph{3. Contract the children without claiming existence.}
For a positive child $X=[0,b]$, the Krawczyk calculation is
\[
c=b/2,\quad F(c)=b^2/4,\quad J=[0,2b],\quad C=1/b,\quad E=[-1,1],
\]
\[
K=b/2-(1/b)(b^2/4)+[-1,1][-b/2,b/2]=[-b/4,3b/4].
\]
Hence $X^+=[0,3b/4]$. The negative child contracts symmetrically.
However $\eta=1$ and the Krawczyk image is not included in its input
box, so these steps supply no root-existence certificate. The following
tables show every recorded attempt, including the initial singular box
and the child excluded by value evaluation.
'''+history_tables('10')+r'''
\paragraph{4. Preserve the final unresolved enclosure matrices.}
The two-subdivision limit is reached with
\[
\boxed{\mathcal U=\left\{
\begin{pmatrix}[-27/64,0]\end{pmatrix},\quad
\begin{pmatrix}[0,729/8192]\end{pmatrix}\right\},\qquad
\texttt{UNRESOLVED}.}
\]
Their union conservatively encloses the possible output zero, but neither
is reported as a verified root box. Algebraically $x=0$ is a root; the
limitation is the implemented regularity-based certification test, not a
proof of nonexistence. All three derivative backends return this same result.
'''+backend_table('10')+trust('10','x+2','[1,3]',r'\mathrm{true}')+r'''
In this example output-root certification remains unresolved while the
independent trust-region test succeeds: the polynomial $x^2$ is defined
and C1 at its zero, and the branch stays fixed. These are different proof
questions.
\end{document}
'''
(stage/'sections/case_studies/10_singular_unresolved_root.tex').write_text(t,encoding='utf-8')

# Add a comparison of all original and new examples, without changing original files.
text=r'''\documentclass[../../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}
\begin{document}
\subsection*{Comparison of Symbolic, Forward and Reverse Differentiation}
Every original example was replayed through the public workflow under all
three derivative selections. The five added examples and the inconsistent
variant were also replayed through all application buttons under each
selection. Complete inputs, settings, interval Jacobians and returned
histories are stored in \texttt{listings/case\_study\_runs/derivative\_methods/}.

The first five cases retained identical boundary and candidate endpoints
and verified-region classifications under all three selections. Their
original calculations above are preserved. For the added cases, the actual
initial Jacobians and final output-root enclosure matrices also agree across
the three runs. This agreement is checked, not assumed; different interval
expression structures can generally give different enclosure widths.
\begin{center}\small
\begin{tabular}{@{}llll@{}}\toprule
Additional case & Symbolic & Forward AD & Reverse AD\\\midrule
Matrix output system & Verified root & Verified root & Verified root\\
Selected square block & Verified patch & Verified patch & Verified patch\\
Compatible overdetermined & Verified root & Verified root & Verified root\\
Inconsistent variant & No root & No root & No root\\
Krawczyk fallback & Verified root & Verified root & Verified root\\
Singular, short budget & Unresolved & Unresolved & Unresolved\\
\bottomrule\end{tabular}\end{center}
Changing the derivative method changes how Jacobian bounds are obtained.
It does not bypass root-existence tests, compatibility checks, stopping
rules or the independent verification of trust regions.
\end{document}
'''
(stage/'sections/case_studies/11_derivative_backend_comparison.tex').write_text(text,encoding='utf-8')

# Keep numbered workflow headings stable; add the AD implementation before 1.3.1.
p=stage/'sections/03_Contribution_revised.tex';s=p.read_text(encoding='utf-8')
a=s.index('The implemented system,');b=s.index(r'\subsection{System Workflow: From Source to Certificate}',a)
intro=r'''The implemented system, \emph{Safe Input Region}, accepts a numerical
Python program, nominal inputs and a joint input domain. It records the
nominal execution, extracts critical-operation and branch equations, and
encloses their zero sets. The same Newton action separately searches for
simultaneous program-output zeros. Margin-separated candidate input boxes
are then checked independently for defined outputs, continuous
differentiability and agreement with the nominal execution path.
The returned verified set can contain several disconnected boxes; it is
not restricted to a single common-radius box. A centred radius can be
inscribed afterwards in a verified component containing the nominal input.

The system combines interval inclusion~\cite{moore2009,neumaier1990},
runtime graph construction and three selectable derivative backends.
Interval Newton uses derivative bounds to contract and classify boxes;
the later Verify action establishes the program-region properties.
The following implementation description explains exactly where symbolic
differentiation and interval AD enter this workflow.

'''
ad=Path('tmp/implemented_derivatives_section.tex').read_text(encoding='utf-8')
p.write_text(s[:a]+intro+ad+'\n'+s[b:],encoding='utf-8')

# Append case studies, retaining the contents of Cases 1.4.1--1.4.5 byte for byte.
p=stage/'sections/04_validation_and_case_studies.tex';s=p.read_text(encoding='utf-8')
s=s.replace('All five programs have critical or branch equations.',
            'The first five programs have critical or branch equations.')
s=s.replace('Every run used symbolic differentiation,', 'The original five displayed calculations used symbolic differentiation,')
addition=r'''
\paragraph{Additional solver routes and derivative selections.}
Cases~\ref{sec:case_added_matrix}--\ref{sec:case_added_singular} supplement
the five boundary examples; none of those examples is removed. Their branch
boundaries lie outside the chosen domains, allowing the button's separate
output-root phase to demonstrate matrix Newton, a selected square block,
overdetermined compatibility, automatic Krawczyk fallback and an unresolved
singular case. Each is run with all three derivative backends. Cases 6--9
use $50$ local steps and $64$ subdivisions per phase; Case 10 deliberately
uses $3$ local steps and $2$ subdivisions. All use $60$ seconds total for
Newton, $60$ seconds for candidate formation and verification separately,
and margin $0.05$. The output-root enclosures are never substituted for
critical or switching boundary enclosures when forming the trust region.

'''
s=s.replace(r'\subfile{case_studies/01_componentwise_interval_newton.tex}',addition+r'\subfile{case_studies/01_componentwise_interval_newton.tex}')
newfiles=['06_matrix_output_roots.tex','07_verified_parameter_patch.tex','08_overdetermined_compatibility.tex',
          '09_automatic_krawczyk_fallback.tex','10_singular_unresolved_root.tex','11_derivative_backend_comparison.tex']
s=s.replace(r'\end{document}', '\n'.join(r'\subfile{case_studies/'+name+'}' for name in newfiles)+'\n'+r'\end{document}')
p.write_text(s,encoding='utf-8')
for old in (root/'sections/case_studies').glob('0[1-5]_*.tex'):
    assert old.read_bytes()==(stage/'sections/case_studies'/old.name).read_bytes()
archive=stage/'listings/case_study_runs/derivative_methods';archive.mkdir(parents=True,exist_ok=True)
for f in replays.glob('*.json'):shutil.copy2(f,archive/f.name)
print('Added five numbered cases plus a derivative comparison; preserved the original five files exactly.')
