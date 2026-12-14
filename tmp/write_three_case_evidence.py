import hashlib
import json
import platform
from decimal import Decimal, localcontext, ROUND_FLOOR, ROUND_CEILING
from fractions import Fraction
from pathlib import Path
import streamlit
import sympy

REPO = Path(__file__).resolve().parents[1]
REPORT = Path(r'D:/Thesis/Thesis_Report/report')
OUT = REPORT/'listings/case_study_runs/simultaneous_three'
d = json.loads((OUT/'03_overdetermined.json').read_text())
r = d['result']['newton_results']

def dec(value, places=12, upper=False):
    f = Fraction(value)
    with localcontext() as ctx:
        ctx.prec = 200
        v = Decimal(f.numerator)/Decimal(f.denominator)
        return format(v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_CEILING if upper else ROUND_FLOOR), 'f')

rows=[]
for i, h in enumerate(a for a in r['newton_checks'][0]['history'] if 'gradient' in a):
    bounds = h['intersection']['x']
    rows.append(f'{i+1} & $f_{i%2+1}$ & $[{dec(bounds[0])},{dec(bounds[1],upper=True)}]$'+r'\\')
lo,hi=r['R'][0]['box']['x']
text=r'''\documentclass[../../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}
\begin{document}
\subsection{Overdetermined System ($q>n$): Compatible Denominator Equations}
\label{sec:case_added_overdetermined}

This program has two distinct critical equations in one input. Related
program outputs alone would not create an overdetermined boundary task;
the two divisions below provide the required equations. All six workflow
buttons were replayed with this source.
\begin{lstlisting}[language=Python]
def f(x):
    g = x*x - 2
    a = 1 / g
    b = 1 / (2*g)
    return a, b
\end{lstlisting}

\paragraph{1. Build, execute and extract the system.}
The domain is $D=[1,2]$ and nominal input is $m=1.5$. At this point
$g=1/4$, so the outputs are $4$ and $2$. The critical divisions give
\[
 F(x)=\begin{pmatrix}x^2-2\\2x^2-4\end{pmatrix}=0,\qquad q=2>n=1,+ \qquad J(D)=\begin{pmatrix}[2,4]\\{}[4,8]\end{pmatrix}.
\]
The root is $\sqrt2$ within $D$. The settings are the common case-study
settings with $64$ allowed subdivisions.

\paragraph{2. Contract all equations on the same interval.}
For the first row at $c=3/2$, the interval Newton calculation is
\[
 f_1(c)=\frac14,\qquad
 N_1=\frac32-\frac{1/4}{[2,4]}=[11/8,23/16].
\]
The second row uses this contracted interval. Its midpoint is $45/32$,
with $f_2(c)=-23/512$ and derivative enclosure $[11/2,23/4]$.
Thus its Newton image, before outward endpoint rounding, is
\[
 N_2=\frac{45}{32}-\frac{-23/512}{[11/2,23/4]}
     =[181/128,3983/2816].
\]
Further alternating row contractions yield the complete stored sequence
below. Displayed bounds are rounded outwards to twelve decimal places;
the exact calculation uses the rational endpoints in the saved record.
\begin{table}[H]\centering\small
\caption{All stored Newton row sweeps for the overdetermined case.}
\begin{tabular}{@{}rll@{}}\toprule
Sweep & Equation & Interval after intersection\\\midrule
'''
text += '\n'.join(rows)
text += r'''
\bottomrule\end{tabular}
\end{table}

\paragraph{3. Certify the selected square block and omitted equation.}
The solver selects the first row as the square subsystem. On the saved
domain $W=[1,2]$, its midpoint derivative is $3$, so $C=1/3$. The
Krawczyk calculation has contraction norm $1/3$ and the outward enclosing
image
\[
 K(W)\subseteq[1.25,1.583333333334]\subset\operatorname{int}(W).
\]
This proves a unique subsystem root in $W$. The omitted row is accepted
only after proving the exact identity
\[
 f_2(x)=2f_1(x).
\]
The stored compatibility proof is \texttt{EXACT\_CONSTANT\_MULTIPLE}
with multiplier $2$. Therefore the certificate applies to the complete
two-equation system. The replay returns one full-box uniqueness record,
no unresolved boxes and no subdivisions:
\[
 |R|=1,\quad |U|=0,\qquad\texttt{status=COMPLETE}.
\]
Let $[\ell,u]$ denote the exact stored root enclosure. Its endpoints are
the following terminating decimals (not rounded display bounds):
\begin{center}\small
'''
text += r'$\ell=\texttt{'+dec(lo,60)+r'}$\\[3pt]'+'\n'
text += r'$u=\texttt{'+dec(hi,60,True)+r'}$'+'\n'
text += r'''\end{center}
The stored final matrix is $X_{\rm final}=([\ell,u])$.

\paragraph{4. Form candidates and verify the program.}
With $\varepsilon=0.05$, the system returns exactly
\[
 C_1=[1,\ell-0.05],\qquad C_2=[u+0.05,2].
\]
Their inner endpoints are approximately $1.364213562373095$ and
$1.464213562373095$, respectively; these approximations do not replace
the exact endpoints above. On $C_1$ both denominators are strictly
negative, and on $C_2$ they are strictly positive. Both returned outputs
are consequently defined and C1 throughout each candidate. There are
no explicit branches and no change of active internal selections.
The independent verification result is
\begin{table}[H]\centering\small
\caption{Actual verification of the overdetermined-case candidates.}
\begin{tabular}{@{}lllll@{}}\toprule
Candidate & Defined outputs & C1 & Nominal path & Verified region\\\midrule
$C_1$ & YES & YES & YES & \texttt{CERTIFIED}\\
$C_2$ & YES & YES & YES & \texttt{CERTIFIED}\\
\bottomrule\end{tabular}
\end{table}
The verified safe region returned by this run is
\[
 \boxed{\mathcal V=[1,\ell-0.05]\cup[u+0.05,2].}
\]
It contains $m=1.5$ in its second component. This result is an interval
certificate for the displayed candidates, not a claim of maximality.
The full-precision record is
\path{listings/case_study_runs/simultaneous_three/03_overdetermined.json}.
\end{document}
'''
# Keep the equation line break separate from the Python literal continuation.
text=text.replace(r'\+', '\n')
(REPORT/'sections/case_studies/08_overdetermined_compatibility.tex').write_text(text,encoding='utf-8')

script=(REPO/'tmp/replay_three_cases.py').read_text()
script=script.replace('ROOT = Path(__file__).resolve().parents[1]', 'ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()')
script=script.replace("OUT = Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/simultaneous_three')", 'OUT = Path(__file__).resolve().parent')
(OUT/'replay_three_cases.py').write_text(script,encoding='utf-8')
files={}
for folder in ['UI','Apply_Interval_Newton_Method','ExecutionTracing','Verify','CriticalOperationDetection','PythonToComputationGraph','Find_Cont_Diff_Interval']:
    for path in (REPO/folder).rglob('*.py'):
        files[path.relative_to(REPO).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
manifest=dict(date='2026-12-14',python=platform.python_version(),streamlit=streamlit.__version__,sympy=sympy.__version__,
              system_source_sha256=files,records={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.glob('*.json') if p.name!='manifest.json'})
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('Written overdetermined case, replay script and source manifest.')
