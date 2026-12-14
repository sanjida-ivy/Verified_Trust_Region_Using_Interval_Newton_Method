from streamlit.testing.v1 import AppTest

app = AppTest.from_string('''
from pathlib import Path
from UI.LeftSidePanel import render_left_side_panel
source = Path('tmp/calc_metrics_diagnostic.py').read_text()
render_left_side_panel(source, 'calc_metrics.py')
''', default_timeout=10)
app.run()
print('Exceptions:', [e.message for e in app.exception])
print('Errors:', [e.value for e in app.error])
print('Nominal fields:', [(n.label, n.value) for n in app.number_input
                          if n.label.startswith('m[')])
