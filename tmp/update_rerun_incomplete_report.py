from pathlib import Path
import json,csv,hashlib
REPO=Path(__file__).resolve().parents[1];REPORT=Path(r'D:/Thesis/Thesis_Report/report');BASE=REPORT/'listings/case_study_runs/algorithm1_parametric_replay';CASES=REPORT/'sections/case_studies'
# Load formatting and calculation functions without executing the old generator.
scope={'__file__':str(REPO/'tmp/update_all_current_cases.py')};src=(REPO/'tmp/update_all_current_cases.py').read_text(encoding='utf-8');exec(src[:src.index('\nspec=')],scope);scope['BASE']=BASE
calc=scope['calculation'];para=scope['para'];display=scope['display'];mat=scope['mat']
def final(d):
 r=d['result']['newton_results'];b=r['final_boundary_matrix'];value=r'\times'.join('['+str(v[0])+','+str(v[1])+']' for v in b.values())
 s=para('Final root enclosure.')
 s+=('The verified solution manifold is enclosed by the box\n' if not r['U'] else 'The hull of the retained unresolved possible-root boxes is\n')+display(r'\boxed{X_{\mathrm{final}}='+value+'}.')
 if not r['U']:s+='Uniqueness is per parameter, not uniqueness of a point in the full box.\n'
 else:s+='This is an outer enclosure, not a verified root-set certificate.\n'
 return s

def candidates(d):
 v=d['result']['interval_verification'];s=para('Candidate construction and verification.')
 if d['key']=='04_division':s+=display(r'E=[-10.05,10.05]\times[-0.05,0.05].')
 else:s+=display(r'E=[-10.05,10.05]\times[-1.05,1.05].')
 s+=r'\begin{center}\small\begin{tabular}{@{}clllll@{}}\toprule Candidate & Box & Defined & C1 & Path & Region\\\midrule'+'\n'
 for i,b in enumerate(v['boxes'],1):s+=f'$C_{i}$ & $'+mat(b['box'])+'$ & '+' & '.join(b[k] for k in ['defined_outputs','smoothness','nominal_path'])+r' & \texttt{'+b['verified_region']+r'}\\'+'\n'
 s+=r'\bottomrule\end{tabular}\end{center}'+'\n';safe=[mat(b['box']) for b in v['boxes'] if b['verified_region']=='CERTIFIED'];s+=display(r'\boxed{\mathcal V='+(r'\cup'.join(safe) or r'\varnothing')+'}.');return s

def complete(d):
 # Keep the actual Case B contraction, then show the additional Case C proof.
 s=calc(d);s=s[:s.index(para('Step 7: Stop or continue.'))]
 if d['key']=='04_division':
  proof=r'''y=x_1,\quad p=x_0,\quad Y=P=[-10,10],\quad y_c=0,\quad C_y=1,
'''+r'''[F](y_c,P)=[0,0],\quad J_yF=[1,1],\quad E=1-1[1,1]=[0,0].'''
  k=r'K_P(Y)=0-1[0,0]+[0,0](Y-0)=[0,0]\subset(-10,10).'
  root=r'\forall x_0\in[-10,10],\quad\exists!x_1=0.'
 else:
  proof=r'''y=p,\quad P_x=[-10,10],\quad Y=[-10,10],\quad y_c=0,\quad C_y=-1,
'''+r'''[F](y_c,P_x)=[-1,1],\quad J_yF=[-1,-1],\quad E=1-(-1)[-1,-1]=[0,0].'''
  k=r'K_{P_x}(Y)=0-(-1)[-1,1]+[0,0](Y-0)=[-1,1]\subset(-10,10).'
  root=r'\forall x\in[-10,10],\quad\exists!p=\sin x\in[-1,1].'
 s+=para('Steps 5C--6: Parametric verification and tightening.')
 for line in proof.splitlines():s+=display(line)
 s+=display(k)+display(r'\|E\|_\infty=0<1,\qquad '+root)
 s+='Intersect the dependent coordinate with the parametric image; retain the full free-parameter interval.\n'
 s+=para('Step 7: Accept the manifold certificate.')+'Store the enclosure in $R_{\\rm man}$. No isolated-root uniqueness is claimed.\n'
 s+=para('Step 8: Subdivision.')+'Skipped: Case C already certifies the boundary graph.\n'
 s+=para('Step 9: Queue result.')+display(r'|R_{\rm man}|=1,\quad |R_{\rm iso}|=|R_{\rm cand}|=|U|=0,\quad Q=\varnothing,\quad\texttt{COMPLETE}.')
 r=d['result']['newton_results'];s+=f"One processed box, one Newton operator evaluation, no subdivisions. Root-search elapsed time: ${r['elapsed_seconds']:.3f}$ seconds (including worker startup).\n"
 return s+final(d)+candidates(d)

p=CASES/'00_critical_operation_cases.tex';text=p.read_text(encoding='utf-8');chunks=text.split(r'\subsubsection{')
for j in range(1,len(chunks)):
 for key in ['04_division','06_reciprocal_product','08_branch_boundary','14_minimum','15_maximum']:
  d=json.loads((BASE/'uploaded_programs'/(key+'.json')).read_text())
  if d['source'] not in chunks[j]:continue
  head=chunks[j][:chunks[j].index(para('Boundary system.'))]
  if key=='04_division':body=complete(d)
  else:
   body=calc(d);body=body.replace(para('Candidate construction and verification.'),final(d)+para('Candidate construction and verification.'),1)
   if key=='06_reciprocal_product':reason='At the initial midpoint the Jacobian has rank zero, so Case C cannot select a regular dependent block. The two boundary lines intersect at $(0,0)$.'
   else:reason='For either dependent-coordinate choice on the initial box, the parametric image is $[-10,10]$, which touches the dependent-box faces. The required strict inclusion fails.'
   body=body.replace(para('Step 7: Stop or continue.'),para('Case C verification attempt.')+reason+'\n'+para('Step 7: Stop or continue.'),1)
   r=d['result']['newton_results'];body=body.replace('The subdivision allowance is exhausted;',f"Root-search elapsed time: ${r['elapsed_seconds']:.3f}$ seconds (including worker startup). The subdivision allowance is exhausted;",1)
  # Replace the old evidence pointer, and preserve the section boundary.
  body=body.split('Full exact trace:')[0]+'Full exact trace: \\path{'+str((BASE/'uploaded_programs'/(key+'.json')).relative_to(REPORT)).replace('\\','/')+'}.\n\n'
  chunks[j]=head+body
  if j==len(chunks)-1:chunks[j]+='\\end{document}\n'
  break
text=r'\subsubsection{'.join(chunks)
text=text.replace(r'Division & 0 & 17 & 16 & 0 & \texttt{INCOMPLETE}',r'Division & 1 & 0 & 0 & 2 & \texttt{COMPLETE}')
text=text.replace('exact endpoints and every iteration are retained in the evidence files.','exact endpoints and every iteration are retained in the evidence files.\nThe six cases previously marked incomplete across both groups were replayed\nwith Algorithm 1 version 3, including Case C. Division and sine now complete;\nthe remaining four cases reach their subdivision allowance.')
# Fix row starts interpreted by LaTeX as optional arguments.
text=text.replace(r'\begin{gathered}[',r'\begin{gathered}{}[').replace(r'\\[',r'\\{}[')
p.write_text(text,encoding='utf-8')
p=CASES/'01_componentwise_interval_newton.tex';old=p.read_text();head=old[:old.index(para('Boundary system.'))];d=json.loads((BASE/'simultaneous_three/01_sine.json').read_text());body=complete(d)+'Full exact trace: \\path{listings/case_study_runs/algorithm1_parametric_replay/simultaneous_three/01_sine.json}.\n\\end{document}\n';s=head+body;s=s.replace(r'\begin{gathered}[',r'\begin{gathered}{}[').replace(r'\\[',r'\\{}[');p.write_text(s,encoding='utf-8')
p=REPORT/'sections/04_validation_and_case_studies.tex';s=p.read_text();s=s.replace(r'Conditional sine & 5 & 24 & 32 & 0 & \texttt{INCOMPLETE}',r'Conditional sine & 1 & 0 & 0 & 1 & \texttt{COMPLETE}');s=s.replace('The five sine records and the compatible-denominator record are width-based\ncandidate enclosures. The square system has a verified unique common root.\nThe counts describe the current solver, replacing the earlier slice/Krawczyk results.','The sine replay now has one verified manifold enclosure and no unresolved boxes.\nThe compatible-denominator record remains a width-based candidate enclosure;\nthe square system has a verified unique common root. The sine evidence is in\n\\path{listings/case_study_runs/algorithm1_parametric_replay/simultaneous_three/}.');p.write_text(s,encoding='utf-8')
p=REPORT/'sections/03_Contribution_revised.tex';s=p.read_text();s=s.replace('The current software replays in the case studies use Cases A and B;\nCase C and the separate manifold record set are an algorithmic extension\nand have not yet been implemented in those replays.','Case C and the separate manifold record set are implemented in the\n``Apply Interval Newton Method'' button (solver version 3). The six\npreviously incomplete case studies have been replayed with this extension.\nAfter successful certification, the dependent coordinates are also\nintersected with the parametric image, retaining all roots while tightening\nthe stored boundary enclosure.');p.write_text(s,encoding='utf-8')
manifest={str(p.relative_to(BASE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in BASE.rglob('*') if p.suffix in ['.json','.csv'] and p.name!='manifest.json'};(BASE/'manifest.json').write_text(json.dumps(manifest,indent=2));print('Updated six case studies and summaries')
