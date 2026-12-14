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
check=json.loads((task/'verified-region.json').read_text())
assert check['boxes'][0]['verified_region']=='CERTIFIED'
files=[Path(name) for name in manifest]
files += [Path('report.'+suffix) for suffix in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg') if (stage/('report.'+suffix)).exists()]
for name in files:
    if (destination/name).exists():
        (task/'original'/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(destination/name,task/'original'/name)
for name in files:
    shutil.copy2(stage/name,destination/name)
    assert hashlib.sha256((stage/name).read_bytes()).digest()==hashlib.sha256((destination/name).read_bytes()).digest()
print('Removed items 8 and 9 from Section 1.4.2 and installed the independently verified coordinatewise region calculation.')
print('Updated report.pdf; previous files preserved in',task/'original')
