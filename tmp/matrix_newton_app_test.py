"""Actual button test of the handwritten simultaneous-system example."""
import contextlib
import io
import sys
from pathlib import Path
from fractions import Fraction

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest

with contextlib.redirect_stdout(io.StringIO()):
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'), default_timeout=20)
    app.session_state['input_source'] = 'def f(x1=1.8,x2=1.2):\n return x1*x1+x2*x2-5, x1*x2-2'
    app.run()
    app.checkbox[0].check().run()
    values = {'D[x1] lower': '1.6', 'D[x1] upper': '2', 'D[x2] lower': '1', 'D[x2] upper': '1.4'}
    for field in app.text_input:
        if field.label in values:
            field.set_value(values[field.label])
    for key in ['prepare', 'execute_nominal_path', 'identify_critical', 'apply_interval_newton']:
        app.button(key=key).click().run()
        assert not app.exception, (key, app.exception)
        assert not app.error, (key, app.error)
    result = app.session_state['trust_region_result']['newton_results']
assert result['mode'] == 'coupled_boundary_roots'
assert result['equation_source'] == 'program_outputs'
assert result['initial_box'] == {'x1': ['8/5','2'], 'x2': ['1','7/5']}
assert result['status'] == 'VERIFIED_ROOT'
first = result['newton_checks'][0]['history'][0]
for name, expected in [('x1', Fraction(727,375)), ('x2', Fraction(22,75))]:
    assert abs(Fraction(first['newton_box'][name][0])-expected) < Fraction(1,10**58)
print('Button result:', result['status'])
print('First Newton image:', {name: [float(Fraction(t)) for t in bounds] for name,bounds in first['newton_box'].items()})
print('Final boxes:', [{name: [float(Fraction(t)) for t in bounds] for name,bounds in box['box'].items()} for box in result['certified_boxes']])
