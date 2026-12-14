from pathlib import Path
from fractions import Fraction as Q
import json,hashlib

t=Path(__file__).resolve().parent
data=json.loads((t/'results.json').read_text())
base=t/'report/sections/case_studies'
def scalar(v):
 q=Q(v)
 return str(q.numerator) if q.denominator==1 else r'\frac{'+str(q.numerator)+'}{'+str(q.denominator)+'}'
def endpoint(v,up=False,digits=12):
 q=Q(v);s=10**digits;n=-((-q.numerator*s)//q.denominator) if up else q.numerator*s//q.denominator
 sign='-' if n<0 else '';z=str(abs(n)).rjust(digits+1,'0')
 return sign+(z[:-digits]+'.'+z[-digits:]).rstrip('0').rstrip('.')
def interval(b,inward=False):return '['+endpoint(b[0],inward)+','+endpoint(b[1],not inward)+']'
def box(b,inward=False):return r'\begin{pmatrix}'+r'\\{}'.join(interval(v,inward) for v in b.values())+r'\end{pmatrix}'
def header(title,label,source):return r'''\documentclass[../../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}
\begin{document}
\subsection{'''+title+'}\n'+r'\label{'+label+'}\n'+r'''\begin{minipage}{\linewidth}
\begin{lstlisting}[language=Python]
'''+source+r'''\end{lstlisting}
\end{minipage}
'''
def run_note():return r'''The listing was replayed through the application's public boundary-search,
candidate-formation, and independent verification functions, using symbolic
differentiation, $50$ local sweeps, $64$ boundary subdivisions, $30$ seconds
per search, and margin $\varepsilon=0.05$. Boundary equations are searched
separately. The displayed decimal root bounds are rounded outwards; verified
input subboxes are rounded inwards. Full-precision stored bounds are used
for all calculations.
'''
def results(r):
 out=r'\paragraph{Verified Trust Region.}'+'\n'+r'''For each returned boundary box $B_j$, expand every coordinate by
$\varepsilon=0.05$, clip to $D$, and subtract the joint box by slab
decomposition:
\[
 E_j=D\cap\prod_i[\underline b_{ji}-0.05,\overline b_{ji}+0.05],
 \qquad\mathcal C=\operatorname{BoxSubtract}(D,\{E_j\}).
\]
'''
 cov=r['coverage']
 for i,b in enumerate(cov['root_vectors'],1):out+=r'\['+'B_{'+str(i)+'}='+box(b['box'])+r'.\]'+'\n'
 out+='The returned candidate boxes are shown below as inward-rounded subboxes.\n'
 for i,c in enumerate(r['candidates']['candidate_boxes'],1):out+=r'\['+'C_{'+str(i)+'}\supseteq\widehat C_{'+str(i)+'}='+box(c['box'],True)+r'.\]'+'\n'
 out+=r'''Independent verification confirmed defined outputs, C1 operations,
and the nominal straight-line execution path on every exact candidate box.
In particular, each denominator interval excludes zero. There are no
additional admissible-output constraints. Consequently,
\[
 \boxed{\mathcal V=\bigcup_j C_j,\qquad\texttt{CERTIFIED}.}
\]
The displayed inward-rounded boxes also inherit that certificate. Excluded
boundary neighbourhoods are not certified by this calculation.
'''
 return out

r=data['matrix']
s=header('Matrix Interval Newton and Separate Critical-Boundary Coverage','sec:case_matrix_newton',r['source'])+run_note()+r'''
\paragraph{1. Initialize the domain and extract denominators.}
\[
 D=\begin{pmatrix}[1.6,2]\\{}[1,1.4]\end{pmatrix},\quad
 (x_1^\circ,x_2^\circ)=(1.8,1.2),\quad
 g_1=x_1^2+x_2^2-5,\quad g_2=2x_1x_2-2.
\]
The nominal denominators are $g_1=-0.32$, $g_2=2.32$, so both divisions
are defined. The factor $2$ changes the second equation from the earlier
$x_1x_2-2=0$ example: its boundary is now $x_1x_2=1$.

\paragraph{2. Check the square denominator system before Newton.}
The simultaneous denominator system and midpoint are
\[
 G=\begin{pmatrix}g_1\\g_2\end{pmatrix},\qquad
 m=\begin{pmatrix}1.8\\1.2\end{pmatrix},\qquad
 G(m)=\begin{pmatrix}-0.32\\2.32\end{pmatrix}.
\]
Its Jacobian would be
\[
 J_G(D)=\begin{pmatrix}[3.2,4]&[2,2.8]\\{}[2,2.8]&[3.2,4]\end{pmatrix},
 \qquad\det J_G(D)\subseteq[2.4,12].
\]
However, the solver first evaluates every equation over $D$:
\[
 [g_1](D)=[-1.44,0.96],\qquad
 [g_2](D)=2[1.6,2][1,1.4]-2=[1.2,3.6].
\]
Because $0\notin[g_2](D)$, the square denominator-system call returns
\texttt{NO\_ROOT} before computing a matrix Newton update. There is no
common root enclosure near $(2,1)$ for these changed equations.
This square-system calculation is auxiliary: the application must still
cover the separate zero set of $g_1$, even when the simultaneous system
has no root. Neither reciprocal output itself has a defined zero.

\paragraph{3. Apply the actual componentwise boundary search.}
For $g_1$, initialize $m=(1.8,1.2)$ and
$\nabla g_1(D)=([3.2,4],[2,2.8])$. The first sweep gives
\begin{align*}
 R_1^{\rm mv}&=-0.32+[2,2.8]([-0.2,0.2])=[-0.88,0.24],\\
 R_1^{\rm dir}&=1.8^2+[1,1.4]^2-5=[-0.76,0.2],\\
 R_1&=[-0.76,0.2],\\
 N_1&=1.8-[-0.76,0.2]/[3.2,4]=[1.7375,2.0375],\\
 X_1^+&=[1.6,2]\cap N_1=[1.7375,2].
\end{align*}
For the second coordinate, reuse that contracted $X_1^+$ while retaining
the sweep midpoint and gradient:
\begin{align*}
 R_2^{\rm mv}&=-0.32+[3.2,4]([1.7375,2]-1.8)=[-0.57,0.48],\\
 R_2^{\rm dir}&=[1.7375,2]^2+1.2^2-5=[-0.54109375,0.44],\\
 R_2&=[-0.54109375,0.44],\\
 N_2&=1.2-R_2/[2,2.8]=[0.98,1.470546875],\\
 X_2^+&=[1,1.4].
\end{align*}
Every subsequent sweep recomputes $m$ and the gradient, then applies these
same residual intersections and coordinate updates. Curved boundary
coverage still contains the nominal point, although $g_1(x^\circ)\ne0$;
the enabled nominal-point refinement therefore subdivides the boundary
search. The replay makes two splits and retains three regular coverage
boxes, with no unresolved boundary boxes. The second denominator has no
boundary in $D$ and is excluded by value evaluation.
'''
s+=r'''\begin{table}[H]\centering\small
\caption{All local boundary-search attempts, including parent refinement.}
\begin{tabular}{@{}clrl@{}}\toprule
Attempt & Boundary & Sweeps & Final disposition \\\midrule
'''
for i,c in enumerate(r['coverage']['newton_checks'],1):s+=f"{i} & $g_{1 if i<6 else 2}$ & {len(c['history'])} & "+r'\texttt{'+c['disposition'].replace('_',r'\_')+r'} \\'+'\n'
s+=r'\bottomrule\end{tabular}\end{table}'+'\n'+results(r)
s+=r'''The nominal input lies in the third exact candidate. The original matrix
root example and its former verified rectangle are therefore replaced by
this union of verified boxes. This changed program no longer supplies a
nontrivial successful square-matrix Newton iteration on the selected domain;
the absence of a common denominator root must remain explicit.
\end{document}
'''
(base/'02_matrix_interval_newton.tex').write_text(s,encoding='utf-8')

r=data['block']
s=header('Selected Square-Block Analysis of a Reciprocal Boundary','sec:case_selected_block_newton',r['source'])+run_note()+r'''
\paragraph{1. Initialize and extract the critical equation.}
\[
 D=\begin{pmatrix}[1,2]\\{}[0,5]\end{pmatrix},\qquad
 (x^\circ,p^\circ)=(1.5,0.5),\qquad g(x,p)=x^2-p=0.
\]
The new nominal input avoids the pole and lies outside the excluded
boundary band. At that input $g=1.75$ and $f=4/7$. Division is the
critical operation; $g=0$ is its denominator boundary.

\paragraph{2. Compute the componentwise boundary enclosure.}
\[
 m=\begin{pmatrix}1.5\\2.5\end{pmatrix},\quad
 g(m)=-0.25,\quad J_g(D)=\begin{pmatrix}[2,4]&[-1,-1]\end{pmatrix}.
\]
For $x$,
\[
 R_x=-0.25+[-1,-1]([-2.5,2.5])=[-2.75,2.25],
 \quad N_x=1.5-R_x/[2,4]=[0.375,2.875],
\]
so $X_x^+=[1,2]$. For $p$, sharpen the mean-value residual by direct
partial-midpoint evaluation:
\[
 R_p=[-2.25,1.75]\cap([1,4]-2.5)=[-1.5,1.5],
\]
\[
 N_p=2.5-[-1.5,1.5]/[-1,-1]=[1,4],\qquad X_p^+=[1,4].
\]
The second sweep leaves the same box. The application returns
\[
 B=\begin{pmatrix}[1,2]\\{}[1,4]\end{pmatrix},\qquad
 \texttt{BOUNDARY\_ENCLOSURE},\quad\texttt{root\_verified=false}.
\]

\paragraph{3. Auxiliary selected square-block certificate.}
To illustrate the selected-block method, separately pass the smooth
denominator equation $g=0$ to the rectangular solver. This auxiliary
calculation is not an output-root certificate for $f=1/g$. The midpoint
Jacobian is $(3,-1)$; the zero-width $p$ column is selected as the regular
dependent-variable block. Keep $x\in[1,2]$ as an interval parameter:
\[
 Y=[1,4],\quad J_Y=[-1,-1],\quad V_Y=[-1,-1],\quad m_Y=2.5,
\]
\[
 r=[1,2]^2-2.5=[-1.5,1.5],\quad
 N_Y=2.5-[-1,-1]r=[1,4]\subseteq Y.
\]
This certifies one $p=x^2$ for every $x\in[1,2]$, returning
\texttt{VERIFIED\_PATCH} for the denominator equation. Those points are
poles of the simulation, not admissible inputs. The application boundary
phase uses componentwise coverage, whereas this selected-block certificate
is a separate lower-level calculation.
'''+results(r)+r'''
The two exact candidates are
\[
 C_-=\begin{pmatrix}[1,2]\\{}[0,0.95]\end{pmatrix},\qquad
 C_+=\begin{pmatrix}[1,2]\\{}[4.05,5]\end{pmatrix}.
\]
Their denominator and output enclosures are
\[
 g(C_-)=[0.05,4],\quad f(C_-)=[0.25,20],\qquad
 g(C_+)=[-4,-0.05],\quad f(C_+)=[-20,-0.25].
\]
The reciprocal derivatives $-2x/g^2$ and $1/g^2$ are continuous on both
boxes because their denominators stay nonzero. The nominal component is
$C_-$, containing $(1.5,0.5)$; its centred inscribed radius is
$\min(0.5,0.5,0.5,0.45)=0.45$.
\end{document}
'''
(base/'03_selected_square_block_interval_newton.tex').write_text(s,encoding='utf-8')

r=data['krawczyk']
s=header('Preconditioned Krawczyk Analysis of a Reciprocal Boundary','sec:case_krawczyk_fallback',r['source'])+run_note()+r'''
\paragraph{1. Extract the boundary and initialize.}
\[
 D=[0,2],\quad x^\circ=1.5,\quad f(x^\circ)=4,\quad g(x)=x^2-2=0.
\]
Division by $g$ is critical. The smooth equation $g=0$ identifies poles,
not zeros of $f$. The application searches it componentwise. On $[0,2]$,
$[g']=[0,4]$ contains zero, so that contractor retains the box and splits
at $1$. The child $[0,1]$ is excluded because $[g]=[-2,-1]$; the child
$[1,2]$ contracts by the scalar midpoint Newton update
\[
 N_k=m_k-\frac{m_k^2-2}{2X_k},\qquad X_{k+1}=X_k\cap N_k.
\]
The completed replay has one split and no unresolved boundary boxes.

\paragraph{2. Auxiliary Krawczyk calculation on the denominator equation.}
For the fallback illustration, separately pass $g=0$ on $[0,2]$ to the
square solver. The initial inverse enclosure fails because $0\in[0,4]$.
The exact midpoint preconditioner and remainder are
\[
 m_0=1,\quad g(m_0)=-1,\quad C=1/2,\quad E=1-C[0,4]=[-1,1].
\]
Hence
\[
 K_0=1-\tfrac12(-1)+[-1,1]([-1,1])=[0.5,2.5],
 \quad X_1=[0,2]\cap K_0=[0.5,2].
\]
The norm bound is $1$, not less than $1$, so this step contracts but
does not certify existence. Retry interval Newton on the smaller box:
\[
 m_1=1.25,\quad g(m_1)=-7/16,\quad J_1=[1,4],\quad V_1=[1/4,1],
\]
\[
 N_1=1.25-[1/4,1](-7/16)=[87/64,27/16]\subseteq[0.5,2].
\]
This proves a unique denominator root, and subsequent updates refine it.
It does not certify the reciprocal program at that root. The following
table gives every update in the auxiliary square call.
\begin{table}[H]\centering\small
\caption{Auxiliary denominator-root calculation; the first operator is Krawczyk.}
\begin{tabular}{@{}cll@{}}\toprule
$k$ & Operator & Retained interval \\\midrule
'''
for i,h in enumerate(r['auxiliary']['history']):s+=str(i)+' & '+('Krawczyk' if h['operator']=='KRAWCZYK' else 'Interval Newton')+' & $'+interval(h['intersection']['x'])+r'$ \\'+'\n'
s+=r'\bottomrule\end{tabular}\end{table}'+'\n'+results(r)
s+=r'''For the actual componentwise boundary result let $B=[\ell,u]$.
The exact returned candidates are $[0,\ell-0.05]$ and $[u+0.05,2]$.
Both reciprocal denominator intervals exclude zero, so both candidates
passed independent verification. The right-hand interval contains $1.5$.
The root is enclosed near $1.414213562373095$; the nominal component
starts near $1.464213562373095$. Its centred inscribed radius is
$1.5-(u+0.05)$. This uses the application's boundary enclosure rather
than the wider final enclosure from the auxiliary fallback calculation.
\end{document}
'''
(base/'04_preconditioned_krawczyk_fallback.tex').write_text(s,encoding='utf-8')

names=['sections/case_studies/'+n for n in ('02_matrix_interval_newton.tex','03_selected_square_block_interval_newton.tex','04_preconditioned_krawczyk_fallback.tex')]+['sections/04_validation_and_case_studies.tex']
root=Path('D:/Thesis/Thesis_Report/report')
(t/'manifest.json').write_text(json.dumps({n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in names},indent=2))
