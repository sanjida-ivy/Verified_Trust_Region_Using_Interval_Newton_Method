import contextlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
root=Path('tmp/additional-method-replays')
def signature(result):
    return [(r['box'],r['status'],r.get('existence_certificate',{}).get('kind')) for r in result['certified_boxes']]
for key in ('06','07','08','08b','09','10'):
    d=json.loads((root/(key+'_symbolic.json')).read_text())
    print('Button case',key,flush=True)
    with (root/(key+'.ui.log')).open('w',encoding='utf-8') as log,contextlib.redirect_stdout(log):
        app=AppTest.from_file(str(Path('UI/streamlit_app.py').resolve()),default_timeout=70)
        app.session_state['input_source']=d['source'];app.run()
        for field in app.number_input:
            if field.label.startswith('m['):field.set_value(d['nominal'][field.label[2:-1]])
        for field in app.checkbox:
            if field.label=='Use separate intervals for each input':field.check()
        app.run()
        for field in app.text_input:
            for name,b in d['domains'].items():
                if field.label==f'D[{name}] lower':field.set_value(b[0])
                if field.label==f'D[{name}] upper':field.set_value(b[1])
        for setting,value in [('newton_seconds',60),('newton_iterations',d['settings']['max_iterations']),
                              ('newton_subdivisions',d['settings']['max_subdivisions']),('interval_epsilon',.05)]:
            app.number_input(key=setting).set_value(value)
        for button in ('prepare','execute_nominal_path','identify_critical'):
            app.button(key=button).click().run()
            assert not app.exception and not app.error,(key,button,str(app.error),str(app.exception))
        for mode,method in [('symbolic','Symbolic Differentiation'),('forward','Forward Mode AD'),('reverse','Reverse Mode AD')]:
            expected=json.loads((root/(key+'_'+mode+'.json')).read_text())
            app.selectbox(key='differentiation_method').select(method).run()
            for button in ('apply_interval_newton','find_differentiable_intervals','verify_intervals'):
                app.button(key=button).click().run()
                assert not app.exception and not app.error,(key,method,button,str(app.error),str(app.exception))
            actual=app.session_state['trust_region_result']
            assert actual['boundary_coverage_results']['root_vectors']==expected['result']['boundary_coverage_results']['root_vectors']
            assert actual['output_root_results']['status']==expected['result']['output_root_results']['status']
            assert signature(actual['output_root_results'])==signature(expected['result']['output_root_results'])
            assert actual['safe_region_results']['candidate_boxes']==expected['candidates']['candidate_boxes']
            assert [(b['box'],b['verified_region']) for b in actual['interval_verification']['boxes']]==[(b['box'],b['verified_region']) for b in expected['verification']['boxes']]
    print('PASS: all three derivative selections match API root matrices and verified regions.',flush=True)
