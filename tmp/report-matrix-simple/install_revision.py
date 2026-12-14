from pathlib import Path
import hashlib
import json
import shutil

task=Path(__file__).resolve().parent
stage=task/'report'
destination=Path('D:/Thesis/Thesis_Report/report')
source=Path('sections/case_studies/02_matrix_interval_newton.tex')
expected=json.loads((task/'install-manifest.json').read_text())['source_sha256']
assert hashlib.sha256((destination/source).read_bytes()).hexdigest()==expected
log=(stage/'report.log').read_text(errors='replace')
assert not any(issue in log for issue in ('LaTeX Error','undefined references','undefined citations','Overfull','Label(s) may have changed'))
files=[source]+[Path('report.'+suffix) for suffix in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg') if (stage/('report.'+suffix)).exists()]
for path in files:
    if (destination/path).exists():
        (task/'original'/path).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(destination/path,task/'original'/path)
for path in files:
    shutil.copy2(stage/path,destination/path)
    assert hashlib.sha256((stage/path).read_bytes()).digest()==hashlib.sha256((destination/path).read_bytes()).digest()
print('Installed simplified Section 1.4.2: removed old items 6-8 and added one Verified Trust Region step naming the Verify module.')
print('Updated report.pdf; previous files preserved in',task/'original')
