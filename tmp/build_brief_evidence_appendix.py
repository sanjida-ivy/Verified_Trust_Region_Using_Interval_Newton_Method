from pathlib import Path
import hashlib
import importlib.metadata
import json
import platform
import shutil
import sys
import zipfile

root=Path(r'D:/Thesis/Thesis_Report/report');repo=Path.cwd()
stage=Path('tmp/report-brief-evidence').resolve();stage.mkdir(parents=True,exist_ok=True)
for folder in ('config','sections','frontmatter','appendices','figures','logos','listings'):
    shutil.copytree(root/folder,stage/folder,dirs_exist_ok=True)
for p in root.iterdir():
    if p.is_file() and p.suffix in ('.tex','.bib','.sty','.bbl'):shutil.copy2(p,stage/p.name)
shutil.copy2('tmp/brief_supporting_appendix.tex',stage/'appendices/01_supporting_materials.tex')
evidence=stage/'listings/case_study_runs'
shutil.copy2('tmp/replay_evidence.py',evidence/'replay_evidence.py')
source=[]
for folder in ('Apply_Interval_Newton_Method','CriticalOperationDetection','ExecutionTracing',
               'PythonToComputationGraph','Find_Cont_Diff_Interval','Find_Non_Differentiable_Points',
               'Verify','UI','tests'):
    source.extend(p for p in (repo/folder).rglob('*.py') if '__pycache__' not in p.parts)
for name in ('requirements.txt','pyproject.toml','README.md'):
    if (repo/name).exists():source.append(repo/name)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
snapshot=evidence/'current_implementation.zip'
with zipfile.ZipFile(snapshot,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(source):z.write(p,str(p.relative_to(repo)))
    z.write(evidence/'replay_evidence.py','tools/replay_evidence.py')
manifest=dict(scope='Current Section 1.4 source-based replays; historical appendix measurements excluded.',
    python=sys.version,platform=platform.platform(),
    packages={d.metadata['Name']:d.version for d in importlib.metadata.distributions() if d.metadata['Name']},
    implementation_sha256={str(p.relative_to(repo)).replace('\\','/'):sha(p) for p in sorted(source)},
    source_snapshot=dict(file=snapshot.name,sha256=sha(snapshot)),
    evidence_sha256={str(p.relative_to(evidence)).replace('\\','/'):sha(p)
                     for p in evidence.rglob('*.json') if p.name!='current_evidence_manifest.json'},
    replay_script_sha256=sha(evidence/'replay_evidence.py'),
    comparison_run_count=33,comparison_program_configurations=11,
    derivative_choices=['Symbolic Differentiation','Forward Mode AD','Reverse Mode AD'])
(evidence/'current_evidence_manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True),encoding='utf-8')
p=stage/'appendices/02_software_documentation.tex';s=p.read_text(encoding='utf-8')
old='''These nominal inputs and targets differ from the archived feedback configuration
in Appendix~\\ref{app:independent-benchmarks}; the values below illustrate the user
interface and must not be read as that case's certificate.'''
new='''These documentation-only nominal inputs and targets are separate from the
current case-study evidence. The provenance distinction is summarised in
Appendix~\\ref{app:independent-benchmarks}; the values below illustrate the user
interface and must not be read as a case-study certificate.'''
assert old in s;s=s.replace(old,new);p.write_text(s,encoding='utf-8')
p=stage/'appendices/03_supplementary_figures.tex';s=p.read_text(encoding='utf-8')
s=s.replace('''interval containment, and the exact-run records in
Appendix~\\ref{ch:supporting_materials} remain the numerical evidence.''',
'''interval containment. The current numerical case-study records are indexed
in Appendix~\\ref{ch:supporting_materials}.''')
s=s.replace('''the overall dependency structure. The archived numerical configuration
is retained in Appendix~\\ref{app:independent-benchmarks}.''',
'''the overall dependency structure. This historical export is separate from
the current case-study replays; Appendix~\\ref{app:independent-benchmarks}
states the provenance distinction.''')
p.write_text(s,encoding='utf-8')
print('Staged concise appendix, current-source snapshot, manifest, and replay script.')
print('Snapshot source files:',len(source),'Evidence JSON records:',len(manifest['evidence_sha256']))
