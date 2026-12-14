from pathlib import Path
import shutil

root=Path(r'D:/Thesis/Thesis_Report/report')
stage=Path('tmp/report-system-flowchart').resolve();stage.mkdir(parents=True,exist_ok=True)
for folder in ('config','sections','frontmatter','appendices','figures','logos','listings'):
    shutil.copytree(root/folder,stage/folder,dirs_exist_ok=True)
for p in root.iterdir():
    if p.is_file() and p.suffix in ('.tex','.bib','.sty','.bbl'):shutil.copy2(p,stage/p.name)
shutil.copy2('tmp/whole_system_flowchart.tex',stage/'appendices/04_interval_ad_flowcharts.tex')
print(stage)
