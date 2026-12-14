from pathlib import Path
import re,hashlib,json
t=Path(__file__).resolve().parent
relative=Path('sections/case_studies/02_matrix_interval_newton.tex')
old=t.parent/'report-critical-cases/original'/relative
s=old.read_text(encoding='utf-8')
source='''def f(x1, x2):
    a = 1 / (x1**2 + x2**2 - 5)
    b = 1 / (2*x1*x2 - 2)

    return a, b
'''
s=re.sub(r'(\\begin\{lstlisting\}\[language=Python\]\n).*?(\\end\{lstlisting\})',lambda m:m[1]+source+m[2],s,count=1,flags=re.S)
s=s.replace('The two outputs give the simultaneous system',r'''\textit{Listing note:} the supplied code uses the second denominator
$2x_1x_2-2$. The calculation below is retained from the preceding worked
example, whose second equation is $x_1x_2-2=0$; it is not a recalculation
of the changed listing.
The retained worked system is''')
(t/'report'/relative).write_text(s,encoding='utf-8')
current=Path('D:/Thesis/Thesis_Report/report')/relative
(t/'manifest.json').write_text(json.dumps({str(relative):hashlib.sha256(current.read_bytes()).hexdigest()}))
# Every calculation after its introductory system is restored byte-for-byte as text.
marker=r'Choose the exact nominal input'
assert s[s.index(marker):]==old.read_text(encoding='utf-8')[old.read_text(encoding='utf-8').index(marker):]
print('Previous numerical calculation restored unchanged; supplied listing substituted.')
