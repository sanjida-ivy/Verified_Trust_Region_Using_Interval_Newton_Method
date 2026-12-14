"""Exercise the corrected boundary-union workflow through Streamlit AppTest."""
import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest

with contextlib.redirect_stdout(io.StringIO()):
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'UI' / 'streamlit_app.py'), default_timeout=20)
    app.session_state['input_source'] = 'def f(x=1,y=1):\n return 1/x+1/y'
    app.run()
    for key in ['prepare', 'execute_nominal_path', 'identify_critical', 'apply_interval_newton',
                'find_differentiable_intervals', 'verify_intervals']:
        app.button(key=key).click().run()
        assert not app.exception, (key, app.exception)
        assert not app.error, (key, app.error)
    result = app.session_state['trust_region_result']
roots = result['newton_results']
assert roots['mode'] == 'vector_boundary_roots'
assert len(roots['root_vectors']) == 2
assert not roots['incomplete']
boxes = result['interval_verification']['boxes']
assert boxes and all(box['status'] == 'CERTIFIED' for box in boxes)
print('Boundary enclosures:', [item['box'] for item in roots['root_vectors']])
print('Candidate:', result['safe_region_results']['candidate_boxes'])
print('Verification statuses:', [box['status'] for box in boxes])
