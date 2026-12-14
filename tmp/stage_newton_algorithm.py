from pathlib import Path
import shutil

root=Path(r'D:/Thesis/Thesis_Report/report');stage=Path('tmp/report-newton-algorithm').resolve()
stage.mkdir(parents=True,exist_ok=True)
for folder in ('config','sections','frontmatter','appendices','figures','logos','listings'):
    shutil.copytree(root/folder,stage/folder,dirs_exist_ok=True)
for p in root.iterdir():
    if p.is_file() and p.suffix in ('.tex','.bib','.sty','.bbl'):shutil.copy2(p,stage/p.name)
p=stage/'sections/03_Contribution_revised.tex';source=p.read_text(encoding='utf-8')
anchor=r'\paragraph{Step 1: Read the domain and extract the equations.}'
assert source.count(anchor)==1
algorithm=Path('tmp/apply_newton_algorithm.tex').read_text(encoding='utf-8')
assert r'\label{alg:apply-interval-newton}' not in source
p.write_text(source.replace(anchor,algorithm+anchor),encoding='utf-8')
print(stage)
