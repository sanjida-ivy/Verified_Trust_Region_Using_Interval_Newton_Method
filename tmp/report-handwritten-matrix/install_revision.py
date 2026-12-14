from pathlib import Path
import hashlib
import json
import shutil

task=Path(__file__).resolve().parent
stage=task/'report'
destination=Path('D:/Thesis/Thesis_Report/report')
manifest=json.loads((task/'install-manifest.json').read_text())
for name,digest in manifest.items():
    assert hashlib.sha256((destination/name).read_bytes()).hexdigest()==digest,name
log=(stage/'report.log').read_text(errors='replace')
assert not any(issue in log for issue in ('LaTeX Error','undefined references','undefined citations','Overfull','Label(s) may have changed'))
data=json.loads((task/'calculated-case.json').read_text())
assert data['root_result']['status']=='VERIFIED_ROOT'
assert data['verification']['boxes'][0]['verified_region']=='CERTIFIED'
files=[Path(name) for name in manifest]
files += [Path('report.'+suffix) for suffix in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg') if (stage/('report.'+suffix)).exists()]
for path in files:
    if (destination/path).exists():
        (task/'original'/path).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(destination/path,task/'original'/path)
for path in files:
    shutil.copy2(stage/path,destination/path)
    assert hashlib.sha256((stage/path).read_bytes()).digest()==hashlib.sha256((destination/path).read_bytes()).digest()
print('Installed handwritten-format matrix case and explicit domain/boundary/margin candidate matrices.')
print('Updated report.pdf. Previous files preserved at',task/'original')
