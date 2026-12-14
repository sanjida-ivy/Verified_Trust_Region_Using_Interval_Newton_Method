from pathlib import Path
import shutil

root=Path(r'D:/Thesis/Thesis_Report/report');stage=Path('tmp/report-appendix-c-flowcharts').resolve()
stage.mkdir(parents=True,exist_ok=True)
for folder in ('config','sections','frontmatter','appendices','figures','logos','listings'):
    shutil.copytree(root/folder,stage/folder,dirs_exist_ok=True)
for p in root.iterdir():
    if p.is_file() and p.suffix in ('.tex','.bib','.sty','.bbl'):shutil.copy2(p,stage/p.name)
shutil.copy2('tmp/appendix_c_system_flowcharts.tex',stage/'appendices/03_whole_system_flowcharts.tex')
p=stage/'report.tex';s=p.read_text(encoding='utf-8')
old=r'\subfile{appendices/03_supplementary_figures.tex}'+'\n'+r'\subfile{appendices/04_interval_ad_flowcharts.tex}'
assert old in s
s=s.replace(old,r'\subfile{appendices/03_whole_system_flowcharts.tex}')
p.write_text(s,encoding='utf-8')
replacements={
 'sections/02a_system_analysis.tex':(
  'evidence chain. The graph views in\nAppendix~\\ref{app:supplementary_figures} help readers inspect the represented\ndependencies and relate the numerical result to the underlying calculation.',
  'evidence chain. Appendix~\\ref{app:whole-system-flowchart} summarises the\nimplemented workflow and its main analysis actions.'),
 'sections/validation_and_case_studies/numerical_simulation_case_studies/branched_feedback_loop_simulation.tex':(
  'The retained graph overview is provided in Appendix~\\ref{app:supplementary_figures}.',
  'The system workflow is summarised in Appendix~\\ref{app:whole-system-flowchart}.'),
 'sections/validation_and_case_studies/numerical_simulation_case_studies/reciprocal_branch_simulation.tex':(
  'An exported runtime-graph view is provided in Appendix~\\ref{app:supplementary_figures}.',
  'The system workflow is summarised in Appendix~\\ref{app:whole-system-flowchart}.'),
 'appendices/01_supporting_materials.tex':(
  'The archived graph figures remain illustrations of dependencies, not\nnumerical verification evidence.',
  'Historical graph exports are not included in this report and do not\nconstitute numerical verification evidence.'),
}
for relative,(old,new) in replacements.items():
    p=stage/relative;s=p.read_text(encoding='utf-8');assert old in s,relative
    p.write_text(s.replace(old,new),encoding='utf-8')
print('Staged Appendix C with six flowcharts; removed the former C and D includes.')
