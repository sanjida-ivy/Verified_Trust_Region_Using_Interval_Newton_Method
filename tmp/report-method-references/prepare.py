from pathlib import Path
import json,hashlib,re
t=Path(__file__).resolve().parent;s=t/'report';d=Path('D:/Thesis/Thesis_Report/report')
rel=Path('sections/03_Contribution_revised.tex');p=s/rel;text=p.read_text(encoding='utf-8')
a=text.index(r'\paragraph{Selection of the local method.}');b=text.index(r'\paragraph{Componentwise Newton for an individual boundary.}',a)
p.write_text(text[:a]+(t/'table.tex').read_text(encoding='utf-8')+text[b:],encoding='utf-8')
bib=s/'references.bib';bib.write_text(bib.read_text(encoding='utf-8')+(t/'new-references.bib').read_text(encoding='utf-8'),encoding='utf-8')
titles=[
 ('01_componentwise_interval_newton.tex','Componentwise Interval Newton: Conditional Sine',
 r'''\noindent\textbf{Method used.} The application encloses the scalar switching
boundary componentwise, keeping both inputs interval-valued. It reports
conservative boundary coverage, then verifies the margin-separated candidates.
'''),
 ('02_matrix_interval_newton.tex','Matrix Interval Newton: Worked Denominator System',
 r'''\noindent\textbf{Method illustrated.} The preserved calculation applies
matrix interval Newton to the displayed square denominator system. The
listing--equation distinction stated below remains explicit; the unresolved
choice between the two versions has not been silently changed. The
application itself searches critical boundaries separately, componentwise.
'''),
 ('03_selected_square_block_interval_newton.tex','Selected Square-Block Interval Newton: Reciprocal Boundary',
 r'''\noindent\textbf{Methods used.} The application first encloses the critical
denominator boundary componentwise. The auxiliary rectangular-solver call
then selects the regular dependent-variable block and verifies a root patch
for the denominator equation, not an admissible root of the reciprocal output.
'''),
 ('04_preconditioned_krawczyk_fallback.tex','Preconditioned Krawczyk Fallback: Reciprocal Boundary',
 r'''\noindent\textbf{Methods used.} The application boundary search uses
componentwise Newton with subdivision. The auxiliary square denominator
solver uses a Krawczyk contraction when inverse enclosure fails, then returns
to interval Newton; its certificate locates a pole of the reciprocal output.
'''),
 ('05_loop_verified_trust_region.tex','Componentwise Interval Newton: While-Loop Simulation',
 r'''\noindent\textbf{Methods used.} Componentwise scalar interval Newton
encloses occurrence-specific loop-guard and denominator boundaries.
Independent interval replay then proves the same iteration count and
nominal guard decisions on the accepted candidate interval.
''')]
names=[str(rel),'references.bib']
for filename,title,note in titles:
 relcase=Path('sections/case_studies')/filename;p=s/relcase;text=p.read_text(encoding='utf-8')
 text=re.sub(r'\\subsection\{[^}]+\}',lambda _:r'\subsection{'+title+'}',text,count=1)
 match=re.search(r'\\label\{[^}]+\}',text);pos=match.end()
 text=text[:pos]+'\n\n'+note+text[pos:];p.write_text(text,encoding='utf-8');names.append(str(relcase))
(t/'manifest.json').write_text(json.dumps({name:hashlib.sha256((d/name).read_bytes()).hexdigest() for name in names},indent=2))
print('Updated cited selection table, bibliography, five brief titles and method notes.')
