"""Run the actual app buttons for the user's exact conditional-sine example."""
import contextlib
from fractions import Fraction
import io
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sympy as sp
from streamlit.testing.v1 import AppTest
from Apply_Interval_Newton_Method.vector_newton import evaluate_box, box_intervals

source='''import math

def conditional_sine(x, p):
    c = math.sin(x) - p
    if c >= 0:
        y = c
    else:
        y = c+1
    return y

x = 2.0
p = 0.5
result = conditional_sine(x, p)
'''
methods=['Symbolic Differentiation','Forward Mode AD','Reverse Mode AD']
output=dict(source=source,domains={'x':['-100','100'],'p':['-100','100']},nominal={'x':2,'p':.5},
            settings=dict(epsilon='0.000001',tolerance='1e-8',max_iterations=1000,
                          max_subdivisions=256,total_root_search_seconds=60),methods={})
with contextlib.redirect_stdout(io.StringIO()):
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'),default_timeout=70)
    app.session_state['input_source']=source
    app.run()
    app.number_input(key='newton_seconds').set_value(60)
    app.number_input(key='newton_subdivisions').set_value(256)
    for key in ('prepare','execute_nominal_path','identify_critical'):
        app.button(key=key).click().run()
        assert not app.exception and not app.error,(key,str(app.exception),str(app.error))
    x,p=sp.symbols('x p',real=True)
    for method in methods:
        app.selectbox(key='differentiation_method').select(method).run()
        for key in ('apply_interval_newton','find_differentiable_intervals','verify_intervals'):
            app.button(key=key).click().run()
            assert not app.exception and not app.error,(method,key,str(app.exception),str(app.error))
        state=app.session_state['trust_region_result']
        roots=state['newton_results']
        coverage=state['boundary_coverage_results']
        region=state['safe_region_results']
        verification=state['interval_verification']
        assert roots['initial_box']==output['domains']
        assert roots['differentiation_method']==method
        assert coverage['differentiation_method']==method
        assert not coverage['incomplete']
        assert region['candidate_boxes'] and not region['unresolved_boxes']
        residuals=[]
        for item in region['candidate_boxes']:
            box=box_intervals(item['box'])
            assert all(box[name].lo <= Fraction(str(value)) <= box[name].hi for name,value in output['nominal'].items())
            residual=evaluate_box(sp.sin(x)-p,{x:box['x'],p:box['p']})
            assert residual.lo>0
            residuals.append([str(residual.lo),str(residual.hi)])
        assert all(item['status']=='CERTIFIED' and item['nominal_path']=='YES' for item in verification['boxes'])
        output['methods'][method]=dict(root_search=roots,boundary_coverage=coverage,region=region,
                                      independent_verification=verification,residual_bounds=residuals)
Path('tmp/conditional_sine_all_methods_results.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
for method,data in output['methods'].items():
    print(method)
    print('  Root status:',data['root_search']['status'])
    for item in data['root_search']['certified_boxes']:
        print('  Verified root patch:',item['box'],'parameters:',item.get('parameter_variables'))
    print('  Individual covering boxes:',len(data['boundary_coverage']['root_vectors']))
    for item,residual in zip(data['region']['candidate_boxes'],data['residual_bounds']):
        print('  C1 region:',{name:[float(Fraction(t)) for t in bounds] for name,bounds in item['box'].items()})
        print('  Residual:',[float(Fraction(t)) for t in residual])
    print('  Independent verification:',data['independent_verification']['totals'])
print('Saved tmp/conditional_sine_all_methods_results.json')
