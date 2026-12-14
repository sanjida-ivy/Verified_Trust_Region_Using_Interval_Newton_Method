from pathlib import Path
from fractions import Fraction as Q
import json

task=Path(__file__).resolve().parent
h=json.loads((task/'calculated-case.json').read_text())['root_result']['newton_checks'][0]['history']

def bound(v,upper=False):
    v=Q(v); scale=10**12
    n=-((-v.numerator*scale)//v.denominator) if upper else (v.numerator*scale)//v.denominator
    sign='-' if n<0 else '';s=str(abs(n)).rjust(13,'0')
    return sign+(s[:-12]+'.'+s[-12:]).rstrip('0').rstrip('.')

def interval(v):return '['+bound(v[0])+','+bound(v[1],True)+']'
def number(v):
    f=float(Q(v))
    if f and abs(f)<0.001:
        m,e=f'{f:.10e}'.split('e');return m+r'\,10^{'+str(int(e))+'}'
    return f'{f:.12f}'.rstrip('0').rstrip('.')

parts=[r'''Each new box is substituted into the same six steps. Tables below show
every midpoint, residual, Newton image, and intersection from the stored
calculation. Midpoints and residuals are approximate displays; interval
endpoints are rounded outwards. The next update uses the full stored
intervals, never the rounded displays.
\begin{table}[H]
\centering\small
\caption{Midpoints and function values for every matrix Newton iteration.}
\begin{tabular}{@{}cllll@{}}
\toprule
$k$ & $c_1^{(k)}$ & $c_2^{(k)}$ & $f_1(c^{(k)})$ & $f_2(c^{(k)})$ \\
\midrule
''']
for i,row in enumerate(h):
    values=[row['midpoint']['x1'],row['midpoint']['x2'],row['f_midpoint'][0][0],row['f_midpoint'][1][0]]
    parts.append('$'+str(i)+'$ & '+' & '.join('$'+number(v)+'$' for v in values)+r' \\'+'\n')
parts.append(r'''\bottomrule
\end{tabular}
\end{table}
\begin{table}[H]
\centering\small
\caption{Both coordinates of each Newton image $N_k=c^{(k)}-V_kF(c^{(k)})$.}
\begin{tabular}{@{}cll@{}}
\toprule
$k$ & $(N_k)_1$ & $(N_k)_2$ \\
\midrule
''')
for i,row in enumerate(h):
    parts.append('$'+str(i)+'$ & $'+interval(row['newton_box']['x1'])+'$ & $'+interval(row['newton_box']['x2'])+r'$ \\'+'\n')
parts.append(r'''\bottomrule
\end{tabular}
\end{table}
\begin{table}[H]
\centering\small
\caption{Root enclosures after every intersection $X^{(k+1)}=X^{(k)}\cap N_k$.}
\label{tab:case-matrix-history}
\begin{tabular}{@{}cll@{}}
\toprule
$k$ & Retained $x_1$ interval & Retained $x_2$ interval \\
\midrule
''')
for i,row in enumerate(h):
    parts.append('$'+str(i)+'$ & $'+interval(row['intersection']['x1'])+'$ & $'+interval(row['intersection']['x2'])+r'$ \\'+'\n')
parts.append(r'''\bottomrule
\end{tabular}
\end{table}

''')
p=task/'report/sections/case_studies/02_matrix_interval_newton.tex'
s=p.read_text(encoding='utf-8');start=s.index('For this example the boxes retain the form');end=s.index(r'\paragraph{7.',start)
s=s[:start]+''.join(parts)+s[end:]
s=s.replace('Choose the nominal input $(1.8,1.2)$.','Choose the exact nominal input $(9/5,6/5)=(1.8,1.2)$.')
p.write_text(s,encoding='utf-8')
