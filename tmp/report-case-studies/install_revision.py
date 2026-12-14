"""Install the checked Case Studies revision, retaining the previous report."""
from pathlib import Path
import hashlib
import json
import shutil

task = Path(__file__).resolve().parent
staged = task/'report'
destination = Path('D:/Thesis/Thesis_Report/report')
manifest = json.loads((task/'install-manifest.json').read_text())
for name, expected in manifest.items():
    actual = destination/name
    assert actual.exists() and hashlib.sha256(actual.read_bytes()).hexdigest() == expected, \
        f'Report changed after preparation: {name}'
log = (staged/'report.log').read_text(errors='replace')
for issue in ('LaTeX Error','undefined references','undefined citations','Overfull','Label(s) may have changed'):
    assert issue not in log, issue
assert (staged/'report.pdf').stat().st_size>10000
files = [Path(name) for name in manifest]
files += [path.relative_to(staged) for path in sorted((staged/'sections/case_studies').glob('*.tex'))]
files += [Path('report.'+suffix) for suffix in ('pdf','aux','toc','lof','lot','loe','out','log','bbl','blg')
          if (staged/('report.'+suffix)).exists()]
backup = task/'original'
for relative in files:
    old = destination/relative
    if old.exists():
        (backup/relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old, backup/relative)
for relative in files:
    target = destination/relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(staged/relative, target)
    assert hashlib.sha256((staged/relative).read_bytes()).digest()==hashlib.sha256(target.read_bytes()).digest()
print('Installed Section 1.4 Case Studies, four worked-example files, supporting reference corrections, and rebuilt report.pdf.')
print('Previous report files retained at:', backup)
