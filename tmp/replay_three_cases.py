import contextlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest

OUT = Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/simultaneous_three')
CASES = [
    dict(key='01_sine', source='import math\n\ndef conditional_sine(x, p):\n    c = math.sin(x) - p\n    if c >= 0:\n        y = c\n    else:\n        y = c + 1\n    return y\n\nx = 2.0\np = 0.5\nresult = conditional_sine(x, p)\n',
         nominal={'x': 2.0, 'p': 0.5}, domains={'x': ['-10','10'], 'p': ['-10','10']}, subdivisions=32),
    dict(key='02_square', source='def f(x1, x2):\n    a = 1 / (x1 - 2)\n    b = 1 / (x2 - 1)\n    return a, b\n',
         nominal={'x1': 2.2, 'x2': 1.2}, domains={'x1': ['1.6','2.4'], 'x2': ['0.6','1.4']}, subdivisions=64),
    dict(key='03_overdetermined', source='def f(x):\n    g = x*x - 2\n    a = 1 / g\n    b = 1 / (2*g)\n    return a, b\n',
         nominal={'x': 1.5}, domains={'x': ['1','2']}, subdivisions=64),
]

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        print('Running', case['key'], flush=True)
        with (OUT/(case['key']+'.log')).open('w', encoding='utf-8') as log, contextlib.redirect_stdout(log):
            app = AppTest.from_file(str(ROOT/'UI/streamlit_app.py'), default_timeout=90)
            app.session_state['input_source'] = case['source']
            print('initial render', file=sys.stderr, flush=True)
            app.run()
            print('initial render done', file=sys.stderr, flush=True)
            for field in app.number_input:
                if field.label.startswith('m['):
                    field.set_value(case['nominal'][field.label[2:-1]])
            for field in app.checkbox:
                if field.label == 'Use separate intervals for each input':
                    field.check()
            app.run()
            print('domains render done', file=sys.stderr, flush=True)
            for field in app.text_input:
                for name, bounds in case['domains'].items():
                    if field.label == f'D[{name}] lower': field.set_value(bounds[0])
                    if field.label == f'D[{name}] upper': field.set_value(bounds[1])
                if len(case['domains']) == 1:
                    bounds = next(iter(case['domains'].values()))
                    if field.label == 'D lower': field.set_value(bounds[0])
                    if field.label == 'D upper': field.set_value(bounds[1])
            for key, value in [('newton_seconds',60), ('newton_iterations',50),
                               ('newton_subdivisions',case['subdivisions']), ('interval_epsilon',0.05)]:
                app.number_input(key=key).set_value(value)
            app.selectbox(key='differentiation_method').select('Symbolic Differentiation')
            steps = []
            disabled = []
            for key in ('prepare','execute_nominal_path','identify_critical','apply_interval_newton',
                        'find_differentiable_intervals','verify_intervals'):
                print(case['key'], key, file=sys.stderr, flush=True)
                if app.button(key=key).disabled:
                    disabled.append(key)
                    print('disabled', key, file=sys.stderr, flush=True)
                    continue
                app.button(key=key).click().run()
                print('done', key, file=sys.stderr, flush=True)
                assert not app.exception, (case['key'],key,[str(e) for e in app.exception])
                assert not app.error, (case['key'],key,[str(e) for e in app.error])
                steps.append(key)
            result = app.session_state['trust_region_result']
            data = dict(case, settings=dict(tolerance=1e-8,max_iterations=50,
                        max_subdivisions=case['subdivisions'],max_seconds=60,precision_limit=80,
                        epsilon=0.05,differentiation_method='Symbolic Differentiation'),
                        completed_buttons=steps,disabled_buttons=disabled,result=result,
                        critical_operations=app.session_state['critical_operations'])
            (OUT/(case['key']+'.json')).write_text(json.dumps(data,indent=2,default=str),encoding='utf-8')
        r=result['newton_results']
        print(case['key'],r['status'],r.get('jacobian_shape'),'R',len(r['R']),'U',len(r['U']),
              'candidates',len(result['safe_region_results']['candidate_boxes']),
              'verification',result.get('interval_verification',{}).get('totals'),'disabled',disabled,flush=True)

if __name__ == '__main__':
    main()
