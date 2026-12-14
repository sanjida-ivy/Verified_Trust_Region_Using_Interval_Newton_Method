from pathlib import Path
import re

root = Path(__file__).resolve().parent/'report'
seen = set()

def visit(path):
    path = path.resolve()
    if path in seen or not path.exists():
        return
    seen.add(path)
    text = re.sub(r'(?m)(?<!\\)%.*$', '', path.read_text(encoding='utf-8'))
    for name in re.findall(r'\\subfile\{([^}]+)\}', text):
        visit(path.parent/name)
    for name in re.findall(r'\\input\{([^}]+)\}', text):
        visit(path.parent/(name if name.endswith('.tex') else name+'.tex'))

visit(root/'report.tex')
text = '\n'.join(path.read_text(encoding='utf-8') for path in seen)
labels = set(re.findall(r'\\label\{([^}]+)\}', text))
references = set(re.findall(r'\\(?:ref|eqref|autoref)\{([^}]+)\}', text))
print('Included source files:', len(seen))
for missing in sorted(references-labels):
    print('MISSING',missing)
    for path in sorted(seen):
        for line, content in enumerate(path.read_text(encoding='utf-8').splitlines(),1):
            if '{'+missing+'}' in content:
                print(path.relative_to(root), line, content.strip())
