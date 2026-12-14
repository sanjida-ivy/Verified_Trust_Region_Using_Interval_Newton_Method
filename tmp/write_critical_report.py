import hashlib
import json
import platform
import sys
from fractions import Fraction
from pathlib import Path
import sympy as sp
import streamlit

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from CriticalOperationDetection.critical_registry import CRITICAL_OPERATIONS
REPORT=Path(r'D:/Thesis/Thesis_Report/report')
OUT=REPORT/'listings/case_study_runs/critical_operations'

def esc(s):
    replacements={'\\':r'\textbackslash{}','_':r'\_','%':r'\%','&':r'\&','#':r'\#','{':r'\{','}':r'\}','$':r'\$','^':r'\textasciicircum{}','~':r'\textasciitilde{}'}
    return ''.join(replacements.get(c,c) for c in str(s))

def num(v): return sp.latex(sp.Rational(str(v)))
def interval(b):return '['+num(b[0])+','+num(b[1])+']'
def math(s):return sp.latex(sp.sympify(s,locals={'x':sp.Symbol('x',real=True)}))

data=[json.loads(p.read_text()) for p in sorted(OUT.glob('[0-9][0-9]_*.json'))]
assert len(data)==27
covered={r['operation'] for d in data for r in d['critical_operations']}
assert set(CRITICAL_OPERATIONS)<=covered, set(CRITICAL_OPERATIONS)-covered
for d in data:assert d['operation'] in {r['operation'] for r in d['critical_operations']},d['key']

text=r'''\documentclass[../../report.tex]{subfiles}
\AtBeginDocument{\setcounter{chapter}{1}}
\AtEndDocument{\bibliographystyle{plainnat}\bibliography{../../references}}
\begin{document}
\subsection{Group I: Critical-Operation Case Studies}
\label{sec:critical_operation_cases}

This group covers every one of the $25$ operation keys in the implemented
critical-operation registry (Table~\ref{tab:critical-operation-registry}).
An additional logarithm case exercises a variable base, and a scalar truth
test covers the detector's non-comparison branch handling. Each of the
$27$ sources was replayed through the current application: build the graph,
execute the nominal path, identify critical operations, apply Interval
Newton, form candidates, and Verify when that control is enabled.

All Group I cases use symbolic differentiation, $\tau=10^{-8}$, $50$
local Newton iterations, $16$ allowed subdivisions, precision limit $80$,
a $60$-second root-search allowance and margin $\varepsilon=1/20$.
Candidate formation also receives $60$ seconds. Verify uses its independent
system limits described in Appendix~\ref{app:reproduction-protocol}.
Only the selected primitive is isolated in each program, except where its
own boundary rule necessarily supplies multiple equations or a parameter
family. A registered critical operation is not necessarily critical at
the nominal input; every chosen nominal execution is valid.

The tables distinguish defined outputs, C1 smoothness, nominal-path
agreement and the final verified-region classification. A smooth, defined
box on another active internal case is not certified for the nominal
path. For unresolved extraction, zero candidates and a disabled Verify
control mean that no safe region was established. They do not prove that
no safe inputs exist. All exact records are in
\path{listings/case_study_runs/critical_operations/}.

\begin{longtable}{@{}rlrrrrl@{}}
\caption{Group I coverage and actual application outcomes.}\\
\toprule Case & Operation & $|R|$ & $|U|$ & Cand. & Safe & Root status\\\midrule\endfirsthead
\toprule Case & Operation & $|R|$ & $|U|$ & Cand. & Safe & Root status\\\midrule\endhead
'''
for i,d in enumerate(data,1):
    r=d['result']['newton_results'];c=d['result']['safe_region_results'];v=d['result'].get('interval_verification',{})
    safe=sum(a['verified_region']=='CERTIFIED' for a in v.get('boxes',[]))
    text+=f'{i} & '+r'\texttt{'+esc(d['operation'])+'} & '+f"{len(r['R'])} & {len(r['U'])} & {len(c['candidate_boxes'])} & {safe} & "+r'\texttt{'+esc(r['status'])+r'}\\'+'\n'
text+=r'\bottomrule\end{longtable}'+'\n'

for i,d in enumerate(data,1):
    r=d['result']['newton_results'];c=d['result']['safe_region_results'];v=d['result'].get('interval_verification',{})
    worked = REPORT/'sections/case_studies/absolute_value_worked.tex'
    if d['key']=='07_abs' and worked.exists():
        text += '\n'+worked.read_text(encoding='utf-8')+'\n'
        continue
    text+='\n'+r'\subsubsection{'+esc(d['title'])+'}\n'+r'\label{case:critical-'+d['key']+'}\n'
    text+=r'\paragraph{1. Source, nominal execution and critical operation.}'+'\n'
    text+=r'\begin{lstlisting}[language=Python]'+'\n'+d['source']+r'\end{lstlisting}'+'\n'
    text+=r'The input is $x$, with $m='+num(d['nominal']['x'])+'$ and $D='+interval(d['domains']['x'])+r'$. The detector records \texttt{'+esc(d['operation'])+r'} as a critical operation.'+'\n'
    boundaries=d['critical_operations'][0].get('b_i',[])
    if isinstance(boundaries,str):boundaries=[boundaries]
    text+=r'Its recorded boundary expression'+('s are ' if len(boundaries)!=1 else ' is ')+', '.join(r'\texttt{'+esc(a)+'}' for a in boundaries)+'.\n'
    text+=r'\paragraph{2. Apply Interval Newton Method.}'+'\n'
    if r['equations']:
        text+=r'The extracted simultaneous system is $F(x)=('+','.join(math(a) for a in r['equations'])+r')^T=0$.'+'\n'
    else:
        text+=r'Extraction does not produce a resolved numerical system. '+esc(r.get('reason',''))+'\n'
    checks=r.get('newton_checks',[])
    hist=next((h for check in checks for h in check.get('history',[]) if 'coordinate_steps' in h),None)
    if hist is not None:
        step=hist['coordinate_steps'][0]
        if not step.get('skipped'):
            text+=r'The first stored row sweep uses $c='+num(hist['midpoint']['x'])+r'$, function value '+r'$'+interval(hist['f_midpoint'][0])+r'$, and derivative enclosure $'+interval(step['derivative'])+r'$. Its Newton image and intersection are'+'\n'
            text+=r'\['+'\n'+r' N='+interval(step['image'])+r',\qquad X^+='+interval(hist['intersection']['x'])+'.\n'+r'\]'+'\n'
    elif r['status']=='COMPLETE':
        text+='The initial all-equation interval-value test excludes common roots; no Newton row contraction is needed.\n'
    text+=r'The actual result is \texttt{'+esc(r['status'])+r'}, with $|R|='+str(len(r['R']))+r'$, $|U|='+str(len(r['U']))+'$ and '+str(r.get('subdivisions',0))+' subdivisions.\n'
    hull=r.get('final_boundary_matrix')
    text+=r'The stored final matrix is $X_{\rm final}='+('('+interval(hull['x'])+')' if hull else r'\varnothing')+'$.\n'
    if r['R']:
        first=r['R'][0];cert=first['existence_certificate']
        text+=r'The root record has \texttt{'+esc(first.get('uniqueness_scope') or 'existence_only')+r'} scope and certificate \texttt{'+esc(cert['kind'])+r'}.'+'\n'
    if r['U']:
        text+='The unresolved domain is preserved. Integer-indexed families are detected, but this simultaneous entry point does not enumerate them into a resolved finite system.\n'
    text+=r'\paragraph{3. Candidate formation and independent verification.}'+'\n'
    if not c['candidate_boxes']:
        text+='Candidate formation returns no boxes because root coverage is incomplete. Verify is disabled, so this run has no program-verification result and no certified safe region.\n'
    else:
        text+=r'\begin{center}\small\begin{tabular}{@{}lllll@{}}\toprule'+'\n'
        text+=r'Candidate interval & Defined & C1 & Path & Region\\\midrule'+'\n'
        for item in v['boxes']:
            text+='$'+interval(item['box']['x'])+'$ & '+item['defined_outputs']+' & '+item['smoothness']+' & '+item['nominal_path']+r' & \texttt{'+esc(item['verified_region'])+r'}\\'+'\n'
        text+=r'\bottomrule\end{tabular}\end{center}'+'\n'
        safe=[item for item in v['boxes'] if item['verified_region']=='CERTIFIED']
        text+=r'The verified safe region returned by the system is $\mathcal V='+ (r'\cup'.join(interval(a['box']['x']) for a in safe) if safe else r'\varnothing')+'$. '
        contains=any(a.get('contains_nominal') for a in safe)
        text+=('It contains the nominal input.' if contains else 'No returned certified safe box contains the nominal input.')+'\n'
        bad=next((a for a in v['boxes'] if a['verified_region']!='CERTIFIED'),None)
        if bad:
            if bad.get('counterexample'):
                text+=r'An actual counterexample is $x='+num(bad['counterexample']['x'])+'$. '
            if bad['nominal_path']=='NO':
                text+='The other candidate has defined, smooth outputs but a different explicit branch or active internal selection; its region classification is therefore unknown for the nominal path.\n'
            else:text+=esc(bad['reason'])+'\n'
    text+=r'The full source, settings and calculation evidence are in \path{listings/case_study_runs/critical_operations/'+d['key']+'.json}.\n'
text+=r'\end{document}'+'\n'
(REPORT/'sections/case_studies/00_critical_operation_cases.tex').write_text(text,encoding='utf-8')

# Keep the script independent of this machine's repository location.
script=(REPO/'tmp/replay_three_cases.py').read_text()
script=script.replace('ROOT = Path(__file__).resolve().parents[1]', 'ROOT = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path.cwd()')
script=script.replace("OUT = Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/simultaneous_three')",'OUT = Path(__file__).resolve().parent')
script=script[:script.index('CASES = [')]+ 'CASES = '+repr([{k:v for k,v in d.items() if k in ['key','operation','title','source','nominal','domains','subdivisions']} for d in data])+'\n\n'+script[script.index('def main():'):]
(OUT/'replay_critical_cases.py').write_text(script,encoding='utf-8')
manifest=dict(date='2026-12-14',python=platform.python_version(),streamlit=streamlit.__version__,sympy=sp.__version__,registry_operations=list(CRITICAL_OPERATIONS),covered_operations=sorted(covered),
    records={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.glob('[0-9][0-9]_*.json')},
    system_source_sha256={p.relative_to(REPO).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for folder in ['UI','Apply_Interval_Newton_Method','ExecutionTracing','Verify','CriticalOperationDetection','PythonToComputationGraph','Find_Cont_Diff_Interval'] for p in (REPO/folder).rglob('*.py')})
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('Written 27 cases; all 25 registry entries and scalar truth test covered.')
