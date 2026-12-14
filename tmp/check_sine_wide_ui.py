import contextlib, io, json, sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from streamlit.testing.v1 import AppTest
record=json.loads(Path('tmp/sine-wide-domain-result.json').read_text(encoding='utf-8'))
base=Path('D:/Thesis/Thesis_Report/report/listings/case_study_runs/boundary_only')
with contextlib.redirect_stdout(io.StringIO()):
 app=AppTest.from_file(str(Path('UI/streamlit_app.py').resolve()),default_timeout=90)
 app.session_state['input_source']=record['source']
 app.run()
 for field in app.text_input:
  if field.label=='D lower': field.set_value('-10')
  if field.label=='D upper': field.set_value('10')
 for key,value in [('newton_seconds',60),('newton_subdivisions',32),('newton_iterations',50),('interval_epsilon',0.05)]:
  app.number_input(key=key).set_value(value)
 for key in ['prepare','execute_nominal_path','identify_critical','apply_interval_newton','find_differentiable_intervals','verify_intervals']:
  app.button(key=key).click().run()
  assert not app.exception,(key,[str(e) for e in app.exception])
  assert not app.error,(key,[str(e) for e in app.error])
 result=app.session_state['trust_region_result']
 assert result['newton_results']['final_boundary_matrix']=={'x':['-10','10'],'p':['-1','1']}
 assert result['safe_region_results']['final_boundary_matrix']==result['newton_results']['final_boundary_matrix']
 from importlib.util import spec_from_file_location,module_from_spec
 spec=spec_from_file_location('replay',base/'replay_evidence.py'); replay=module_from_spec(spec);spec.loader.exec_module(replay)
 actual=replay.signature(result,result['safe_region_results'],result['interval_verification'])
 expected=replay.signature(record['result'],record['candidates'],record['verification'])
 assert actual==expected,[k for k in actual if actual[k]!=expected[k]]
 assert not any('Program output root enclosures' in x.value for x in app.subheader)
 assert any('C_{1}' in x.value for x in app.latex)
 assert any('C_{2}' in x.value for x in app.latex)
 assert len(result['safe_region_results']['candidate_boxes'])==2
 assert not result['safe_region_results']['nominal_point_in_candidates']
 summary=dict(source=record['source'],domains=record['domains'],nominal=record['nominal'],settings=record['settings'],buttons=['prepare','execute_nominal_path','identify_critical','apply_interval_newton','find_differentiable_intervals','verify_intervals'],matches_public_api=True,signature=actual)
 (base/'01_wide_domain_ui.json').write_text(json.dumps(summary,indent=2,default=str)+'\n',encoding='utf-8')
print('PASS: all six UI buttons; exact boundary, candidate and verification results match the public API.')
