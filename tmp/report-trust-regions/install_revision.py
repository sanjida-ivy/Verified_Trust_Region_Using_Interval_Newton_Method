"""Install the verified-region case studies and preserve previous report files."""
from pathlib import Path
import hashlib
import json
import shutil

task=Path(__file__).resolve().parent
stage=task/'report'
destination=Path('D:/Thesis/Thesis_Report/report')
manifest=json.loads((task/'install-manifest.json').read_text())
for name,digest in manifest.items():
    assert hashlib.sha256((destination/name).read_bytes()).hexdigest()==digest, \
        f'Report source changed after preparation: {name}'
log=(stage/'report.log').read_text(errors='replace')
for issue in ('LaTeX Error','undefined references','undefined citations','Overfull','Label(s) may have changed'):
    assert issue not in log,issue
data=json.loads((task/'calculated-regions.json').read_text())
for name,item in data.items():
    assert not item['coverage']['incomplete'],name
    assert any(box.get('verified_region')=='CERTIFIED' for box in item['verification']['boxes']),name
assert (stage/'report.pdf').stat().st_size>10000
files=[Path(name) for name in manifest]
files += [Path('report.'+suffix) for suffix in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg')
          if (stage/('report.'+suffix)).exists()]
backup=task/'original'
for relative in files:
    old=destination/relative
    if old.exists():
        (backup/relative).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(old,backup/relative)
for relative in files:
    shutil.copy2(stage/relative,destination/relative)
    assert hashlib.sha256((stage/relative).read_bytes()).digest()==hashlib.sha256((destination/relative).read_bytes()).digest()
print('Installed verified trust regions for all four case studies and the conditional_sine replacement.')
print('Rebuilt report.pdf and synchronized main-report sidecars.')
print('Previous files preserved at:',backup)
