from pathlib import Path
import json,hashlib,shutil
t=Path(__file__).resolve().parent
stage=t/'report';dest=Path('D:/Thesis/Thesis_Report/report')
m=json.loads((t/'manifest.json').read_text())
for n,h in m.items():assert hashlib.sha256((dest/n).read_bytes()).hexdigest()==h,n
log=(stage/'report.log').read_text(errors='replace')
assert not any(x in log for x in ('LaTeX Error','undefined references','undefined citations','Overfull','Label(s) may have changed'))
for r in json.loads((t/'results.json').read_text()).values():
 assert not r['coverage']['incomplete']
 assert r['verification']['boxes'] and all(b['verified_region']=='CERTIFIED' for b in r['verification']['boxes'])
files=[Path(n) for n in m]+[Path('report.'+x) for x in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg') if (stage/('report.'+x)).exists()]
for n in files:
 if (dest/n).exists():
  (t/'original'/n).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest/n,t/'original'/n)
for n in files:
 shutil.copy2(stage/n,dest/n)
 assert (stage/n).read_bytes()==(dest/n).read_bytes()
print('Installed reciprocal critical-operation examples, corrected method descriptions, and recomputed verified regions. Original files backed up in',t/'original')
