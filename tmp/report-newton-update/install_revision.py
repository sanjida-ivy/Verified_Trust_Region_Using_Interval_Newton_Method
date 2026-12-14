"""Install the compiled, checked report revision and preserve previous files."""
from pathlib import Path
import hashlib
import json
import shutil

task = Path(__file__).resolve().parent
staged = task / 'report'
destination = Path('D:/Thesis/Thesis_Report/report')
relative_source = Path('sections/03_Contribution_revised.tex')
manifest = json.loads((task / 'install-manifest.json').read_text())
assert hashlib.sha256((destination / relative_source).read_bytes()).hexdigest() == manifest['source_sha256'], \
    'The report source changed after preparation; review it before installing.'
log = (staged / 'report.log').read_text(errors='replace')
for issue in ('LaTeX Error', 'undefined references', 'undefined citations', 'Overfull', 'Label(s) may have changed'):
    assert issue not in log, issue
assert (staged / 'report.pdf').stat().st_size > 10000
files = [relative_source] + [Path('report.' + extension) for extension in
    ('pdf', 'aux', 'toc', 'lof', 'lot', 'loe', 'out', 'log', 'bbl', 'blg')
    if (staged / ('report.' + extension)).exists()]
backup = task / 'original'
for relative in files:
    old = destination / relative
    if old.exists():
        (backup / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(old, backup / relative)
for relative in files:
    shutil.copy2(staged / relative, destination / relative)
    assert hashlib.sha256((staged / relative).read_bytes()).digest() == hashlib.sha256((destination / relative).read_bytes()).digest()
print('Installed revised sections 1.3.2.1 and 1.3.2.2, rebuilt report.pdf, and synchronized main-report sidecars.')
print('Original files preserved at:', backup)
