import contextlib,io
from pathlib import Path
from streamlit.testing.v1 import AppTest
with contextlib.redirect_stdout(io.StringIO()):
 app=AppTest.from_file(str(Path('UI/streamlit_app.py').resolve()),default_timeout=45)
 app.session_state['input_source']='def reciprocal_product(x0,x1):\n product=x0*x1\n result=1.0/product\n return result\nx0=1\nx1=2\nresult=reciprocal_product(x0,x1)'
 app.run()
 for w in app.text_input:
  if w.label=='D lower':w.set_value('-10')
  if w.label=='D upper':w.set_value('10')
 app.number_input(key='newton_seconds').set_value(10)
 app.number_input(key='newton_subdivisions').set_value(32)
 for key in ['prepare','execute_nominal_path','identify_critical','apply_interval_newton']:
  app.button(key=key).click().run();assert not app.exception;assert not app.error
 result=app.session_state['trust_region_result']['newton_results']
 assert result['incomplete']
 assert result['final_boundary_matrix']=={'x0':['-10','10'],'x1':['-10','10']}
 assert any('coverage incomplete' in w.value for w in app.markdown)
 assert any(r'X_{\mathrm{final}}=' in w.value for w in app.latex)
 app.button(key='find_differentiable_intervals').click().run()
 assert not app.exception
 assert not app.session_state['trust_region_result']['safe_region_results']['candidate_boxes']
print('PASS: reciprocal product displays stored X_final, labels incomplete coverage, and defers candidates.')
