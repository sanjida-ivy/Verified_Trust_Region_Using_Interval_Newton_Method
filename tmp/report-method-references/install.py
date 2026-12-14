from pathlib import Path
import json,hashlib,shutil
t=Path(__file__).resolve().parent;s=t/'report';d=Path('D:/Thesis/Thesis_Report/report')
m=json.loads((t/'manifest.json').read_text())
for n,h in m.items():assert hashlib.sha256((d/n).read_bytes()).hexdigest()==h,n
log=(s/'report.log').read_text(errors='replace')
assert not any(x in log for x in ('LaTeX Error','undefined references','undefined citations','Overfull','Label(s) may have changed'))
files=[Path(n) for n in m]+[Path('report.'+x) for x in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg') if (s/('report.'+x)).exists()]
for n in files:
 if (d/n).exists():
  (t/'original'/n).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(d/n,t/'original'/n)
locked=[]
for n in files:
 try:shutil.copy2(s/n,d/n)
 except PermissionError:locked.append(str(n))
print('Installed checked Table 1.5, bibliography additions, shortened case titles and brief method notes.')
print('Locked files:',locked)
print('PDF:',s/'report.pdf')
