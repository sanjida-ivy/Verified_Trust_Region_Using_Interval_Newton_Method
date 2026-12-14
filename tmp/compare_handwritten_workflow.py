"""Compare the actual Apply button with the supplied handwritten example."""
import contextlib
import io
import json
import sys
from pathlib import Path
from fractions import Fraction
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from UI import LeftSidePanel

original_panel = LeftSidePanel.render_left_side_panel

def exact_example_domains(*args, **kwargs):
    values = original_panel(*args, **kwargs)
    values[0]['input_domains'] = {'x1': ('1.6', '2'), 'x2': ('1', '1.4')}
    return values

results = []
for source in ['def f(x1=1.8,x2=1.2):\n return x1*x1+x2*x2-5, x1*x2-2',
               'def f(x1=1.8,x2=1.2):\n return abs(x1*x1+x2*x2-5)+abs(x1*x2-2)']:
    with contextlib.redirect_stdout(io.StringIO()), patch.object(LeftSidePanel, 'render_left_side_panel', exact_example_domains):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'UI' / 'streamlit_app.py'), default_timeout=20)
        app.session_state['input_source'] = source
        app.session_state['analysis_limits_profile'] = 'high-v1'
        app.run()
        for key in ['prepare', 'execute_nominal_path', 'identify_critical', 'apply_interval_newton']:
            app.button(key=key).click().run()
            assert not app.exception, (key, app.exception)
            assert not app.error, (key, app.error)
        result = app.session_state['trust_region_result']['newton_results']
        assert result['initial_box'] == {'x1': ['8/5', '2'], 'x2': ['1', '7/5']}, result['initial_box']
        first_steps = []
        for search in result['boundary_searches']:
            h = search['newton_checks'][0]['history'][0]
            first_steps.append(dict(equation=search['equation'], **h))
        results.append(dict(source=source, mode=result['mode'], initial_box=result['initial_box'],
                            incomplete=result['incomplete'], first_steps=first_steps,
                            enclosures=result['root_vectors']))
Path('tmp/handwritten_button_results.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
for result in results:
    print(result['source'])
    print('Initial box:', result['initial_box'], 'complete:', not result['incomplete'])
    print('First steps:', result['first_steps'])
    print('Final boundary boxes:', [{name: [float(Fraction(t)) for t in bounds]
                                     for name, bounds in item['box'].items()} for item in result['enclosures']])
