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
result=json.loads((task/'system-results.json').read_text())
assert not result['coverage']['incomplete']
assert len(result['coverage']['newton_checks'][0]['history'])==2
assert result['verification']['boxes'][0]['verified_region']=='CERTIFIED'
assert result['output_roots']['status']=='UNRESOLVED' and result['output_roots']['subdivisions']==32
files=[Path(name) for name in manifest]
files += [Path('report.'+suffix) for suffix in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg') if (stage/('report.'+suffix)).exists()]
for name in files:
    if (destination/name).exists():
        (task/'original'/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(destination/name,task/'original'/name)
for name in files:
    shutil.copy2(stage/name,destination/name)
    assert hashlib.sha256((stage/name).read_bytes()).digest()==hashlib.sha256((destination/name).read_bytes()).digest()
print('Installed Section 1.4.1 rewritten from the actual public-system run, with matrix calculations, candidates, and verification results.')
print('Updated report.pdf. Previous files preserved at',task/'original')
