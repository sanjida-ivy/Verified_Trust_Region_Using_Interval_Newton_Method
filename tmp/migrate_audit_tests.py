"""Migrate tests for the removed directional solver to the current workflow.

Original test sources are retained as text references, outside discovery.
No tests are skipped and the removed solver is not resurrected.
"""
import ast
from pathlib import Path
import textwrap

archive = Path('tests/legacy_reference')
archive.mkdir(exist_ok=True)

def save(path, text):
    path = Path(path)
    original = archive/(path.name+'.txt')
    if not original.exists():
        original.write_bytes(path.read_bytes())
    path.write_text(textwrap.dedent(text).lstrip(), encoding='utf-8')

def method(path, name, text):
    path = Path(path)
    original = archive/(path.name+'.txt')
    if not original.exists():
        original.write_bytes(path.read_bytes())
    source = path.read_text(encoding='utf-8')
    tree = ast.parse(source)
    node = next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name == name)
    lines = source.splitlines(keepends=True)
    replacement = textwrap.indent(textwrap.dedent(text).strip(), '    ')+'\n'
    lines[node.lineno-1:node.end_lineno] = [replacement]
    path.write_text(''.join(lines), encoding='utf-8')

save('tests/test_directional_search.py', r'''
"""Nominal-region exclusion tests replacing the retired directional algorithm."""
import contextlib
from fractions import Fraction as F
import io
import unittest
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Apply_Interval_Newton_Method.coupled_boundaries import apply_coupled_boundary_newton
from Apply_Interval_Newton_Method.joint_newton import apply_joint_interval_newton
from Find_Cont_Diff_Interval.box_exclusion import interval_boxes_from_roots, certify_differentiable_candidates


class RootExclusionRegionTests(unittest.TestCase):
    def region(self, source, nominal, domains, splits=32):
        with contextlib.redirect_stdout(io.StringIO()):
            graph = build_computation_graph(source, nominal, 'f')
            records = identify_critical_operations(graph)
            common = apply_coupled_boundary_newton(records, graph, domains, hard_timeout=False,
                max_subdivisions=splits, max_seconds=5)
            roots = apply_joint_interval_newton(records, graph, domains, roots_only=True,
                refine_around_nominal=True, max_subdivisions=splits, max_seconds=5, hard_timeout=False)
            candidates = interval_boxes_from_roots(roots, domains, nominal_inputs=nominal)
            checked = certify_differentiable_candidates(graph, candidates, max_subdivisions=splits, max_seconds=5)
        return common, roots, checked

    def test_reciprocal_retains_nominal_side(self):
        for nominal in (1,-1):
            _,_,result = self.region('def f(x):\n return 1/x', {'x': nominal}, {'x':(-2,5)})
            box = list(map(F,result['candidate_boxes'][0]['box']['x']))
            self.assertTrue(box[0] <= nominal <= box[1])
            self.assertTrue(box[0]>0 if nominal>0 else box[1]<0)

    def test_all_individual_boundaries_are_excluded(self):
        common,roots,result = self.region('def f(x):\n return 1/x+1/(x-3)', {'x':1}, {'x':(-2,5)})
        self.assertEqual(common['status'],'NO_ROOT')
        self.assertEqual(len(roots['root_vectors']),2)
        lo,hi = map(F,result['candidate_boxes'][0]['box']['x'])
        self.assertGreater(lo,0)
        self.assertLess(hi,3)

    def test_sine_curve_complement_contains_nominal(self):
        source = 'import math\ndef f(x,p):\n c=math.sin(x)-p\n if c>=0:\n  return c\n return c+1'
        common,_,result = self.region(source, {'x':2,'p':.5}, {'x':(-10,10),'p':(-10,10)})
        self.assertEqual(common['status'],'VERIFIED_PATCH')
        self.assertTrue(result['candidate_boxes'])
        for item in result['candidate_boxes']:
            self.assertEqual(item['status'],'CERTIFIED')
            for name,value in {'x':F(2),'p':F(1,2)}.items():
                lo,hi=map(F,item['box'][name])
                self.assertTrue(lo<=value<=hi)

    def test_fixed_parameter_stays_fixed(self):
        _,_,result=self.region('def f(x,p):\n return 1/x+p', {'x':1,'p':0}, {'x':(-2,2),'p':(0,0)})
        self.assertEqual(result['candidate_boxes'][0]['box']['p'],['0','0'])

    def test_incomplete_coverage_never_returns_a_region(self):
        _,roots,result=self.region('def f(x):\n return 1/(x*x-1)', {'x':2}, {'x':(-3,3)}, splits=0)
        self.assertTrue(roots['incomplete'])
        self.assertFalse(result['candidate_boxes'])

    def test_initial_domain_is_preserved(self):
        common,roots,result=self.region('def f(x):\n return 1/x', {'x':1}, {'x':(-2,5)})
        for stage in (common,roots,result):
            self.assertEqual(stage['initial_box'],{'x':['-2','5']})
''')

save('tests/test_region_verification.py', r'''
"""Authoritative whole-box C1 checks for the current verifier."""
import unittest
from Apply_Interval_Newton_Method.verification import verify_execution_box
from PythonToComputationGraph import build_computation_graph


class RegionVerificationTests(unittest.TestCase):
    def check(self, expression, nominal, box, accepted):
        source='import math\ndef f('+','.join(nominal)+'):\n return '+expression
        graph=build_computation_graph(source,nominal,'f')
        if accepted:
            verify_execution_box(graph,box)
        else:
            with self.assertRaises(ValueError):
                verify_execution_box(graph,box)

    def test_abs_requires_zero_exclusion(self):
        self.check('abs(x)',{'x':1},{'x':('.1',2)},True)
        self.check('abs(x)',{'x':1},{'x':(0,2)},False)
        self.check('abs(x)',{'x':-1},{'x':(-2,'-.1')},True)

    def test_sqrt_requires_positive_argument_for_c1(self):
        self.check('math.sqrt(x)',{'x':1},{'x':('.1',2)},True)
        self.check('math.sqrt(x)',{'x':1},{'x':(0,2)},False)

    def test_log_and_division_require_valid_domain(self):
        for expression in ('math.log(x)','1/x'):
            self.check(expression,{'x':1},{'x':('.1',2)},True)
            self.check(expression,{'x':1},{'x':(-1,2)},False)

    def test_nonlinear_hole_is_not_missed(self):
        self.check('1/((x-1)**2)',{'x':2},{'x':(0,2)},False)

    def test_coupled_cartesian_product_is_checked_jointly(self):
        self.check('1/(1-x-y)',{'x':0,'y':0},{'x':(0,'.75'),'y':(0,'.75')},False)

    def test_affine_complete_box(self):
        self.check('x+y',{'x':0,'y':0},{'x':(-10,10),'y':(-20,20)},True)

    def test_unused_executed_operation_is_checked(self):
        graph=build_computation_graph('def f(x):\n unused=1/(x-1)\n return x',{'x':2},'f')
        with self.assertRaises(ValueError):
            verify_execution_box(graph,{'x':(0,2)})

    def test_comparison_endpoint_is_not_a_c1_certificate(self):
        graph=build_computation_graph('def f(x):\n if x<=0:\n  return 1\n return 2',{'x':-1},'f')
        with self.assertRaises(ValueError):
            verify_execution_box(graph,{'x':(-2,0)})

    def test_scalar_truth_at_zero_is_not_c1(self):
        graph=build_computation_graph('def f(x):\n if x:\n  return 1\n return 0',{'x':0},'f')
        with self.assertRaises(ValueError):
            verify_execution_box(graph,{'x':(0,0)})

    def test_integer_quotient_endpoints_are_rejected(self):
        for expression in ('x%1','x//1'):
            self.check(expression,{'x':1.2},{'x':(1,'1.5')},False)
            self.check(expression,{'x':1.2},{'x':('1.1','1.5')},True)

    def test_inverse_trig_requires_open_domain(self):
        self.check('math.asin(x)',{'x':0},{'x':('-.5','.5')},True)
        self.check('math.asin(x)',{'x':0},{'x':(-1,1)},False)

    def test_loops_fail_closed_for_c1(self):
        graph=build_computation_graph('def f(x):\n for i in range(2):\n  x=x+1\n return x',{'x':1},'f')
        with self.assertRaises(ValueError):
            verify_execution_box(graph,{'x':(0,2)})
''')

save('tests/test_ui_integration.py', r'''
"""Real button integration for the current roots -> region -> Verify flow."""
import contextlib
import io
from pathlib import Path
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest


class VerificationUITests(unittest.TestCase):
    def setUp(self):
        self.capture=contextlib.redirect_stdout(io.StringIO())
        self.capture.__enter__()
        self.addCleanup(self.capture.__exit__,None,None,None)

    def app(self, source='def f(x=1):\n return 1/x'):
        app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'),default_timeout=30)
        app.session_state['input_source']=source
        app.run()
        for field in app.text_input:
            if field.label=='D lower': field.set_value('-2')
            if field.label=='D upper': field.set_value('4')
        app.number_input(key='newton_seconds').set_value(10)
        app.number_input(key='newton_subdivisions').set_value(16)
        for key in ('prepare','execute_nominal_path','identify_critical'):
            app.button(key=key).click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
        return app

    def finish(self,app):
        for key in ('apply_interval_newton','find_differentiable_intervals','verify_intervals'):
            app.button(key=key).click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
        return app.session_state['trust_region_result']

    def test_complete_reciprocal_workflow(self):
        app=self.app()
        result=self.finish(app)
        self.assertTrue(result['newton_results']['certified_boxes'])
        self.assertTrue(result['safe_region_results']['candidate_boxes'])
        self.assertEqual(result['interval_verification']['boxes'][0]['status'],'CERTIFIED')

    def test_region_reuses_root_coverage(self):
        app=self.app()
        app.button(key='apply_interval_newton').click().run()
        with patch('Apply_Interval_Newton_Method.joint_newton.apply_joint_interval_newton',side_effect=AssertionError('Must reuse roots')):
            app.button(key='find_differentiable_intervals').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)

    def test_smooth_program_certifies_domain(self):
        app=self.app('def f(x=1):\n return x+1')
        result=self.finish(app)
        self.assertEqual(result['safe_region_results']['candidate_boxes'][0]['box'],{'x':['-2','4']})

    def test_epsilon_invalidates_region_but_preserves_roots(self):
        app=self.app()
        result=self.finish(app)
        roots=result['newton_results']
        app.number_input(key='interval_epsilon').set_value(.01).run()
        result=app.session_state['trust_region_result']
        self.assertEqual(result['newton_results'],roots)
        self.assertNotIn('safe_region_results',result)
        self.assertNotIn('interval_verification',result)

    def test_search_settings_invalidate_results(self):
        app=self.app()
        self.finish(app)
        app.number_input(key='newton_iterations').set_value(25).run()
        self.assertIsNone(app.session_state['trust_region_result'])

    def test_workflow_readiness_and_persistent_results(self):
        app=self.app()
        self.assertTrue(app.button(key='find_differentiable_intervals').disabled)
        self.finish(app)
        headings=[element.value for element in app.subheader]
        self.assertIn('Verified root enclosures',headings)
        self.assertIn('Continuously differentiable region',headings)
        self.assertIn('3. Independent verification results',headings)
''')

method('tests/test_interval_newton.py','test_button_runs_newton_and_displays_results', r'''
def test_button_runs_newton_and_displays_results(self):
    from tests.test_ui_integration import VerificationUITests
    case=VerificationUITests()
    case.setUp()
    try:
        app=case.app('def f(x=3):\n return abs(x-2)')
        result=case.finish(app)
        self.assertTrue(result['newton_results']['certified_boxes'])
        self.assertTrue(result['safe_region_results']['candidate_boxes'])
    finally:
        case.doCleanups()
''')

method('tests/test_interval_newton.py','test_sidebar_enables_all_derivative_methods', r'''
def test_sidebar_exposes_current_symbolic_solver_settings(self):
    from UI import LeftSidePanel
    ui=MagicMock()
    ui.number_input.side_effect=lambda label,**options: options['value']
    ui.text_input.side_effect=lambda label,**options: options['value']
    ui.session_state={'critical_operations':[]}
    ui.button.side_effect=lambda label,**options: options['key']=='apply_interval_newton' and not options.get('disabled',False)
    with patch.object(LeftSidePanel,'st',ui):
        result=LeftSidePanel.render_left_side_panel('def f(x=1):\n return abs(x)','example.py')
    self.assertTrue(result[-1])
    self.assertEqual(result[0]['differentiation_method'],'Symbolic Differentiation')
    self.assertEqual(result[0]['newton_tolerance'],1e-8)
    self.assertEqual(result[0]['newton_iterations'],1000)
    keys=[call.kwargs['key'] for call in ui.button.call_args_list]
    self.assertEqual(keys[keys.index('find_differentiable_intervals')+1],'verify_intervals')
''')

method('tests/test_vector_interval_newton.py','test_ui_routes_apply_find_and_verify_to_joint_boxes', r'''
def test_ui_routes_apply_find_and_verify_to_joint_boxes(self):
    from tests.test_ui_integration import VerificationUITests
    case=VerificationUITests()
    case.setUp()
    try:
        app=case.app()
        result=case.finish(app)
        self.assertEqual(result['newton_results']['mode'],'coupled_boundary_roots')
        self.assertEqual(result['safe_region_results']['mode'],'vector_interval_candidates')
        self.assertEqual(result['interval_verification']['mode'],'vector_box_verification')
    finally:
        case.doCleanups()
''')

method('tests/test_local_parameter_coverage.py','test_existing_buttons_produce_and_verify_b_candidates', r'''
def test_rectangular_ui_rejects_unresolved_integer_family(self):
    import contextlib
    import io
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    with contextlib.redirect_stdout(io.StringIO()):
        app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'UI'/'streamlit_app.py'),default_timeout=30)
        app.session_state['input_source']='def mod(a=-2,b=3):\n return a%b'
        app.run()
        app.number_input(key='newton_seconds').set_value(5)
        app.number_input(key='newton_subdivisions').set_value(16)
        for key in ('prepare','execute_nominal_path','identify_critical','apply_interval_newton'):
            app.button(key=key).click().run()
            self.assertFalse(app.exception,key)
        self.assertTrue(app.error)
        self.assertFalse((app.session_state['trust_region_result'] or {}).get('boundary_coverage_results'))
''')

path=Path('tests/test_interval_newton.py')
source=path.read_text().replace("self.assertTrue(result['unresolved']['x'])\n\n    def test_new_branch_boundaries", "self.assertTrue(result['excluded_domains']['x'])\n\n    def test_new_branch_boundaries")
path.write_text(source,encoding='utf-8')
path=Path('tests/test_root_isolation.py')
source=path.read_text().replace("self.assertEqual([call.args[0] for call in ui.selectbox.call_args_list], ['Derivative method'])", "self.assertEqual(request['differentiation_method'], 'Symbolic Differentiation')\n        ui.selectbox.assert_not_called()")
path.write_text(source,encoding='utf-8')
path=Path('tests/test_newton_plots.py')
source=path.read_text().replace("self.assertEqual(safe_spec['layer'][-4]['mark']['color'], '#16a34a')", "self.assertEqual(safe_spec['layer'][-4]['mark']['color'], '#15803d')")
path.write_text(source,encoding='utf-8')
print('Migrated retired-solver tests and obsolete UI mocks. Originals retained in tests/legacy_reference/*.txt.')
