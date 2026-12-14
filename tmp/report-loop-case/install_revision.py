"""Install the checked loop case study while preserving the previous report."""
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
result=json.loads((task/'calculated-loop.json').read_text())
assert not result['coverage']['incomplete']
assert [item['nominal_path'] for item in result['verification']['boxes']]==['NO','YES','NO']
accepted=[item for item in result['verification']['boxes'] if item['verified_region']=='CERTIFIED']
assert len(accepted)==1 and accepted[0]['box']['x']==['21/20','39/20']
files=[Path(name) for name in manifest]
files.append(Path('sections/case_studies/05_loop_verified_trust_region.tex'))
files += [Path('report.'+suffix) for suffix in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg')
          if (stage/('report.'+suffix)).exists()]
backup=task/'original'
for relative in files:
    old=destination/relative
    if old.exists():
        (backup/relative).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(old,backup/relative)
for relative in files:
    target=destination/relative
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(stage/relative,target)
    assert hashlib.sha256((stage/relative).read_bytes()).digest()==hashlib.sha256(target.read_bytes()).digest()
print('Installed Section 1.4.5: complete while-loop case with verified trust region [1.05, 1.95].')
print('Updated report.pdf and synchronized main-report sidecars.')
print('Previous files preserved at:',backup)
