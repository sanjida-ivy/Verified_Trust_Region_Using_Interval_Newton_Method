from pathlib import Path
import hashlib
import json
import shutil

task=Path(__file__).resolve().parent
stage=task/'report'
destination=Path('D:/Thesis/Thesis_Report/report')
relative=Path('sections/case_studies/02_matrix_interval_newton.tex')
expected=json.loads((task/'install-manifest.json').read_text())['source_sha256']
assert hashlib.sha256((destination/relative).read_bytes()).hexdigest()==expected
log=(stage/'report.log').read_text(errors='replace')
for issue in ('LaTeX Error','undefined references','undefined citations','Overfull','Label(s) may have changed'):
    assert issue not in log,issue
result=json.loads((task/'verified-matrices.json').read_text())
assert result['verification']['boxes'][0]['verified_region']=='CERTIFIED'
files=[relative]+[Path('report.'+suffix) for suffix in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg')
                  if (stage/('report.'+suffix)).exists()]
backup=task/'original'
for name in files:
    old=destination/name
    if old.exists():
        (backup/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(old,backup/name)
for name in files:
    shutil.copy2(stage/name,destination/name)
    assert hashlib.sha256((stage/name).read_bytes()).digest()==hashlib.sha256((destination/name).read_bytes()).digest()
print('Installed clarified Section 1.4.2 with root, margin-expanded, and verified-region interval matrices.')
print('Updated report.pdf; previous files preserved at:',backup)
