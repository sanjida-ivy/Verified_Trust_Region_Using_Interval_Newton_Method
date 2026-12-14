from pathlib import Path
import shutil

root = Path(r'D:/Thesis/Thesis_Report/report')
stage = Path('tmp/report-apply-method').resolve()
stage.mkdir(parents=True, exist_ok=True)
for folder in ('config', 'sections', 'frontmatter', 'appendices', 'figures', 'logos', 'listings'):
    shutil.copytree(root / folder, stage / folder, dirs_exist_ok=True)
for item in root.iterdir():
    if item.is_file() and item.suffix in ('.tex', '.bib', '.sty', '.bbl'):
        shutil.copy2(item, stage / item.name)
relative = Path('sections/03_Contribution_revised.tex')
original = (root / relative).read_text(encoding='utf-8')
start = original.index(r'\subsubsection{Boundary Enclosures and Verified Roots by Interval Newton}')
end = original.index(r'\subsubsection{Find Verified Input Interval}', start)
old = original[start:end]
table_start = old.index(r'\begin{table}')
table_end = old.index(r'\end{table}', table_start) + len(r'\end{table}')
replacement = Path('tmp/apply_method_section.tex').read_text(encoding='utf-8')
replacement = replacement.replace('METHOD_TABLE', old[table_start:table_end])
updated = original[:start] + replacement + '\n' + original[end:]
(stage / relative).write_text(updated, encoding='utf-8')
(stage / 'original-section-source.tex').write_text(original, encoding='utf-8')
print(stage)
print(f'Replaced {old.count(chr(10))} lines with {replacement.count(chr(10))} lines; remaining sections unchanged.')
