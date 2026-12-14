import contextlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest

root=Path('tmp/current-case-replays')
for path in root.glob('*.tex.json'):
    d=json.loads(path.read_text())
    print('Button replay:',d['filename'],flush=True)
    with (root/(d['filename']+'.ui.log')).open('w',encoding='utf-8') as log, contextlib.redirect_stdout(log):
        app=AppTest.from_file(str(Path('UI/streamlit_app.py').resolve()),default_timeout=70)
        app.session_state['input_source']=d['source']
        app.run()
        for field in app.number_input:
            if field.label.startswith('m['):
                name=field.label[2:-1]
                field.set_value(d['nominal'][name])
        for field in app.checkbox:
            if field.label=='Use separate intervals for each input':
                field.check()
        app.run()
        for field in app.text_input:
            for name,bounds in d['domains'].items():
                if field.label==f'D[{name}] lower':field.set_value(bounds[0])
                if field.label==f'D[{name}] upper':field.set_value(bounds[1])
        for key,value in [('newton_seconds',60),('newton_iterations',50),
                          ('newton_subdivisions',d['settings']['max_subdivisions']),('interval_epsilon',.05)]:
            app.number_input(key=key).set_value(value)
        for key in ('prepare','execute_nominal_path','identify_critical','apply_interval_newton',
                    'find_differentiable_intervals','verify_intervals'):
            app.button(key=key).click().run()
            assert not app.exception and not app.error,(key,str(app.exception),str(app.error))
        actual=app.session_state['trust_region_result']
        assert actual['boundary_coverage_results']['root_vectors']==d['result']['boundary_coverage_results']['root_vectors']
        assert actual['safe_region_results']['candidate_boxes']==d['candidates']['candidate_boxes']
        assert [(b['box'],b['verified_region']) for b in actual['interval_verification']['boxes']]==[(b['box'],b['verified_region']) for b in d['verification']['boxes']]
    print('PASS: boundary matrices, candidate matrices and verified regions match.',flush=True)
