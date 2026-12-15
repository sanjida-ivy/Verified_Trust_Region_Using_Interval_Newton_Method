from pathlib import Path
import json,hashlib
report=Path(r'D:/Thesis/Thesis_Report/report');base=report/'listings/case_study_runs/loop_multiple_critical';source=(base/'conditional_sine_loop.py').read_text();wide=json.loads((base/'01_conditional_sine_loop.json').read_text());local=json.loads((base/'02_conditional_sine_loop_local.json').read_text())
s=r'''\documentclass[../../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}
\begin{document}
\subsubsection{Conditional Sine Loop with Division and Minimum Selection}
\label{sec:case_loop_multiple_critical}
\begin{lstlisting}[language=Python]
'''+source+r'''\end{lstlisting}
\[
 m=(2,0.5)^T,\qquad D=[-10,10]^2.
\]
Both replays use symbolic differentiation, $\tau=10^{-8}$, $50$ Newton
iterations per box, $32$ allowed subdivisions, $60$ seconds, precision
limit $80$, and $\varepsilon=0.05$.

\paragraph{Nominal execution: two loop iterations.}
For each iteration, evaluate $c_k=\sin x_k-0.5$. Both $c_k$ are positive,
and $2c_k<3$, so $y_k=1/c_k+2c_k$:
\begin{center}\small
\begin{tabular}{@{}rrrrrl@{}}\toprule
Iteration & $x_k$ & $c_k$ & $2c_k$ & $y_k$ & $y_k>3.3$\\\midrule
1 & $2.0$ & $0.409297427$ & $0.818594854$ & $3.261805914$ & False\\
2 & $2.1$ & $0.363209367$ & $0.726418733$ & $3.479651694$ & True\\
\bottomrule\end{tabular}\end{center}
The first iteration updates $x\gets x+0.1$; the second executes
\texttt{break}. Direct Python execution prints
\[
 \boxed{\texttt{3.479651694293306}}.
\]
The \texttt{abs(c)} branch is present in the program but is not executed
on this nominal path. The static loop is replayed through its two recorded
occurrences; this is not a proof of termination for all inputs in $D$.

\paragraph{Critical operations and extracted equations.}
There are eight critical occurrences: four in each iteration. Division
and the positive-branch guard share a boundary, leaving six distinct equations.
Define $c_k(x,p)=\sin(x+k\delta)-p$, $k=0,1$, where the stored constants are
\[
 \delta=\frac{3602879701896397}{36028797018963968},\qquad
 \beta=\frac{3715469692580659}{1125899906842624}.
\]
These are the exact binary floating-point literals for $0.1$ and $3.3$
used in extraction. Write $h(c)=1/c+\min(3,2c)-\beta$.
\begin{center}\small
\begin{tabular}{@{}lll@{}}\toprule
Recorded operation & Boundary & Nominal requirement\\\midrule
\texttt{c > 0} & $c_k=0$ & $c_k>0$\\
\texttt{1/c} & $c_k=0$ & $c_k\ne0$\\
\texttt{min(3,2*c)} & $3-2c_k=0$ & $2c_k<3$\\
\texttt{y > 3.3} & $h(c_k)=0$ & $h(c_0)<0$, $h(c_1)>0$\\
\bottomrule\end{tabular}\end{center}
The button solves the simultaneous system
\[
 F(x,p)=\bigl(c_0,\ 3-2c_0,\ h(c_0),\ c_1,\ 3-2c_1,\ h(c_1)\bigr)^T=0,
 \qquad q=6>n=2.
\]
It does not search the union of individual switching and singular surfaces.

\paragraph{Wide-domain replay: Steps 1--2.}
Initialize $Q=\{D\}$ and the accepted/unresolved lists as empty.
The first two exclusion evaluations give
\[
 [c_0](D)=[-1,1]-[-10,10]=[-11,11],\qquad
 [3-2c_0](D)=[-19,25].
\]
Both contain zero. The third equation requires
\[
 \frac1{[c_0](D)}=\frac1{[-11,11]},
\]
which the interval evaluator rejects because the denominator contains zero.
It records \texttt{Division denominator contains zero.}

\paragraph{Wide-domain replay: Steps 3--9.}
The arithmetic failure occurs before midpoint, Jacobian or Newton-image
calculation. No Newton iteration or bisection is performed. The unfinished
initial box is retained in $U$:
\[
 |R|=0,\quad |U|=1,\quad\text{subdivisions}=0,\quad
 \boxed{\texttt{INCOMPLETE}}.
\]
'''+f"Root-search elapsed time: ${wide['result']['newton_results']['elapsed_seconds']:.3f}$ seconds, including worker startup.\n"+r'''
\paragraph{Final root enclosure: wide domain.}
\[
 \boxed{X_{\mathrm{final}}=[-10,10]\times[-10,10]\quad\text{(unresolved hull)}.}
\]
\paragraph{Candidate construction and verification: wide domain.}
Candidate construction is deferred and Verify is disabled. No safe region
is certified on $D$. Analytically, $c_0=0$ and $3-2c_0=0$ cannot hold
together, but the current evaluator does not use this symbolic contradiction
before encountering the undefined interval division. The incomplete outcome
therefore describes an implementation limitation, not evidence of a common root.

\paragraph{Local replay: Steps 1--2.}
To test preservation of the observed loop execution, replay the same program on
\[
 D_{\rm loc}=[1.999,2.001]\times[0.499,0.501].
\]
This is an additional local verification domain, not a replacement for the
wide-domain experiment. Interval evaluation gives the outward bounds
\[
 [c_0](D_{\rm loc})\subset[0.407880,0.410714],\qquad
 0\notin[c_0](D_{\rm loc}).
\]
Step 2 excludes the box from the simultaneous-root search immediately.

\paragraph{Local replay: Steps 3--9.}
Steps 3--8 are unnecessary after exclusion. The queue becomes empty:
\[
 |R|=|U|=0,\quad\text{subdivisions}=0,\quad\boxed{\texttt{COMPLETE}}.
\]
'''+f"Root-search elapsed time: ${local['result']['newton_results']['elapsed_seconds']:.3f}$ seconds, including worker startup.\n"+r'''
\paragraph{Final root enclosure: local domain.}
\[
 \boxed{X_{\mathrm{final}}=\varnothing.}
\]
This states that no simultaneous boundary root was retained. Safety and
loop-path preservation are established separately below.

\paragraph{Candidate construction and verification: local domain.}
With no root enclosure to expand, candidate formation returns
$C_1=D_{\rm loc}$. Verify replays both recorded loop occurrences on this
whole box. Enclosing calculations, rounded outwards to six decimal places, are
\begin{center}\small
\begin{tabular}{@{}rlll@{}}\toprule
Iteration & $[c_k]$ & $[2c_k]$ & $[1/c_k+2c_k]$\\\midrule
1 & $[0.407880,0.410714]$ & $[0.815761,0.821427]$ & $[3.250551,3.273123]$\\
2 & $[0.361704,0.364714]$ & $[0.723408,0.729428]$ & $[3.465284,3.494119]$\\
\bottomrule\end{tabular}\end{center}
The table displays rounded enclosures of calculations made with exact stored
endpoints; the rounded intervals are not reused as arithmetic operands.
Both denominator intervals are positive and both minimum selections choose
$2c_k<3$. The break conditions satisfy
\[
 \sup[y_0]\le3.273123<3.3,\qquad
 \inf[y_1]\ge3.465284>3.3.
\]
Thus every input in $C_1$ continues once and then breaks on its second
iteration, preserving the nominal internal selections and loop path.
\begin{center}\small
\begin{tabular}{@{}lllll@{}}\toprule
Candidate & Defined & C1 & Nominal path & Region\\\midrule
$D_{\rm loc}$ & YES & YES & YES & \texttt{CERTIFIED}\\
\bottomrule\end{tabular}\end{center}
\[
 \boxed{\mathcal V=[1.999,2.001]\times[0.499,0.501]},\qquad
 [f](\mathcal V)\subset[3.465284,3.494119].
\]
This is a certified local box, not a maximum region. Certificates concern
real arithmetic with the recorded constants, rather than a floating-point
roundoff analysis of Python/libm.

\paragraph{Reproducible evidence.}
Source, nominal iterations, full graph, interval calculations and both
application replays are stored in
\path{listings/case_study_runs/loop_multiple_critical/}.
The wide and local result files are
\path{01_conditional_sine_loop.json} and
\path{02_conditional_sine_loop_local.json}, respectively.
\end{document}
'''
(report/'sections/case_studies/12_loop_multiple_critical.tex').write_text(s,encoding='utf-8')
p=report/'sections/04_validation_and_case_studies.tex';s=p.read_text();s=s.replace('The case studies are organised into two groups.','The case studies are organised into three groups.');s=s.replace('All reported outcomes come from the application replays;', 'Group III adds a while-loop with branching, division and minimum selection.\nAll reported outcomes come from the application replays;');s=s.replace(r'\end{document}',r'''\subsection{Group III: Loops, Branches and Multiple Critical Operations}
\label{sec:loop_multiple_critical_group}
This group combines repeated critical-operation occurrences with a changing
loop state and a data-dependent break condition. The same program is tested
on the common wide domain and on an explicitly stated local domain.
\subfile{case_studies/12_loop_multiple_critical.tex}
\end{document}''',1);p.write_text(s,encoding='utf-8')
manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in base.iterdir() if p.suffix in ['.json','.py'] and p.name!='manifest.json'};(base/'manifest.json').write_text(json.dumps(manifest,indent=2));print('Added Group III with wide and certified local application results')
