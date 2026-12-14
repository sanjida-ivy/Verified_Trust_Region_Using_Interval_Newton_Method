from pathlib import Path
import shutil

root = Path(r'D:/Thesis/Thesis_Report/report')
stage = Path('tmp/report-boundary-framework').resolve()
stage.mkdir(parents=True, exist_ok=True)
for folder in ('config', 'sections', 'frontmatter', 'appendices', 'figures', 'logos', 'listings'):
    shutil.copytree(root / folder, stage / folder, dirs_exist_ok=True)
for item in root.iterdir():
    if item.is_file() and item.suffix in ('.tex', '.bib', '.sty', '.bbl'):
        shutil.copy2(item, stage / item.name)
relative = Path('sections/03_Contribution_revised.tex')
source = (root / relative).read_text(encoding='utf-8')
start = source.index(r'\subsubsection{Apply Interval Newton Method}')
end = source.index(r'\subsubsection{Find Verified Input Interval}', start)
old = source[start:end]
new = old.replace('This button searches the user-supplied input domain for two kinds of zeros:\ncritical or branch boundaries, and zeros of the program outputs. It uses\none search procedure with different local Newton operators.', r'''The main boundary-search task is to enclose the zeros of every equation
extracted from critical operations and branch comparisons. The implemented
\emph{generalized interval Newton framework} combines interval contraction,
exclusion tests and subdivision. Here ``generalized'' names this shared
software framework; it does not mean that one square-matrix inverse formula
can solve every problem. The same button additionally searches program
output zeros as a separate simultaneous-equation problem.''')
new = new.replace('standard verified numerical analysis~\\cite{moore2009,neumaier1990}.', r'''standard verified numerical analysis~\cite[Chapter~8]{moore2009}.
Neumaier gives the corresponding nonlinear existence, iteration and
parameter-dependent theory~\cite[Sections~5.1--5.6]{neumaier1990}.
Kubica describes componentwise operators and branch-and-prune for solution
sets~\cite[Sections~2--3]{kubica2011}; his later published solver study
develops this framework further~\cite{kubica2015}. These sources support
the numerical methods; extracting equations from Python graphs and the
application's dispatch policy are implementation choices.''')
anchor = '\\paragraph{Step 2: Calculate interval values and derivatives.}'
addition = r'''\paragraph{The generalized boundary problem.}
Collect the extracted equations as a vector, but define the required set
using ``at least one boundary is zero'' rather than ``all are zero'':
\begin{align*}
 G(x)&=(g_1(x),\ldots,g_m(x))^T,\\
 Z_i&=\{x\in D:g_i(x)=0\text{ and }g_i\text{ is defined at }x\},\\
 Z_{\partial}&=\bigcup_{i=1}^{m}Z_i
 =\{x\in D:\text{at least one defined }g_i(x)=0\}.
\end{align*}
For example, division by $a(x)$ contributes $g_i=a$, while a comparison
$a(x)\ge b(x)$ contributes $g_i=a-b$. The equality marks a possible
switching boundary, irrespective of which comparison side the nominal
execution takes. Domain inequalities, such as positivity for a logarithm,
are checked separately in the later verification step.

For each equation, use a root-preserving contractor $C_i$: a rule that
shrinks $X$ without removing any zero of that equation,
\[
 Z_i\cap X\subseteq C_i(X)\subseteq X.
\]
The componentwise Newton update in Step~3 is the implemented boundary
contractor. Apply it separately to every $g_i$ and combine the retained
boxes by union. Do not apply $C_1,C_2,\ldots,C_m$ successively to the same
box as though all boundaries had to vanish together. In particular,
$G(x)=(x,x-1)^T=0$ has no common root, but its boundary union is $\{0,1\}$.

For each $g_i$, return a list $\mathcal B_i$ of accepted conservative
enclosures and a list $\mathcal U_i$ of unresolved boxes. The required
containment is
\[
 Z_{\partial}\subseteq\bigcup_{i=1}^{m}
 \left(\bigcup_{B\in\mathcal B_i}B\;\cup\!
       \bigcup_{U\in\mathcal U_i}U\right).
\]
This guarantee is for the equations successfully extracted from the
recorded execution. Unvisited branches, unrecorded loop iterations,
extraction failures and incompletely enumerated boundary families cannot
be declared covered. Such failures make the search incomplete. A full-domain
unresolved return on worker timeout is a conservative fallback. A retained
box is an outer enclosure of possible zeros; it need not contain a zero,
and not every point inside it is a zero.

'''
assert anchor in new
new = new.replace(anchor, addition + anchor)
new = new.replace('If any required equation has $0\\notin[f_i](X)$, there is no common\nroot in that box: discard it.', 'For a boundary, $0\\notin[g_i](X)$ excludes that boundary only.\nFor a simultaneous system, $0\\notin[f_i](X)$ for any component excludes\na common root. Other boundary equations still require their own searches.')
new = new.replace('\\caption{Local method selection for boundary and output-root searches.}', '\\caption{Local operators in the generalized framework: individual boundaries and the separate simultaneous-root search.}')
new = new.replace('\\paragraph{Step 4: Contract the simultaneous output equations.}', '\\paragraph{Step 4: Additional simultaneous-root search.}')
new = new.replace('The output operator depends on the number of equations $q$ and inputs $n$.', 'The following routes solve the program output equations simultaneously.\nThey do not replace the separate searches needed for the boundary union.\nThe operator depends on the number of equations $q$ and inputs $n$.')
new = new.replace('For a square system or selected square block, if a verified inverse', 'This fallback belongs to the square/block simultaneous-root routines;\nthe current individual-boundary routine skips zero-containing derivative\ndivision and uses subdivision instead. For a square system or selected\nsquare block, if a verified inverse')
(stage / relative).write_text(source[:start] + new + source[end:], encoding='utf-8')
(stage / 'original-section-source.tex').write_text(source, encoding='utf-8')
assert source[:start] == (stage / relative).read_text(encoding='utf-8')[:start]
assert (stage / relative).read_text(encoding='utf-8').endswith(source[end:])
print('Staged boundary-focused revision; all other sections unchanged.')
