from fractions import Fraction
import unittest
from unittest.mock import MagicMock, patch

import sympy as sp

from Apply_Interval_Newton_Method import isolate_boundary_roots, apply_interval_newton
from Apply_Interval_Newton_Method import root_isolation
from CriticalOperationDetection import identify_critical_operations
from ExecutionTracing.runtime import BudgetExceeded
from ExecutionTracing.analysis_limits import ANALYSIS_SECONDS, MAX_SUBDIVISIONS
from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton
from PythonToComputationGraph import build_computation_graph
from UI import boundary_plot, newton_results


class RootIsolationTests(unittest.TestCase):
    def setUp(self):
        self.x = sp.Symbol('x', real=True)

    def assert_encloses(self, root, value):
        lo, hi = map(Fraction, root['exact_bounds'])
        self.assertLessEqual(lo, Fraction(value))
        self.assertGreaterEqual(hi, Fraction(value))
        self.assertTrue(root['root_verified'])

    def test_four_separate_roots_across_whole_domain(self):
        x = self.x
        search = isolate_boundary_roots(x*(x-2)*(x+50)*(x-75), x, (-100, 100))
        self.assertTrue(search['search_complete'])
        self.assertEqual(len(search['roots']), 4)
        self.assertEqual(search['unresolved_intervals'], [])
        self.assertGreater(search['subdivisions'], 0)
        for root, value in zip(search['roots'], (-50, 0, 2, 75)):
            self.assert_encloses(root, value)
            self.assertTrue(root['tolerance_reached'])
        self.assertTrue(any(check['disposition'] == 'SUBDIVIDED' for check in search['newton_checks']))

    def test_shared_split_points_and_domain_endpoints_are_not_lost_or_duplicated(self):
        search = isolate_boundary_roots(self.x**2-1, self.x, (-2, 2))
        self.assertTrue(search['search_complete'])
        self.assertEqual(len(search['roots']), 2)
        for root, value in zip(search['roots'], (-1, 1)):
            self.assert_encloses(root, value)
            self.assertGreater(len(root['check_ids']), 1)
        endpoints = isolate_boundary_roots(self.x**2-1, self.x, (-1, 1))
        self.assertTrue(endpoints['search_complete'])
        self.assertEqual(len(endpoints['roots']), 2)
        for root, value in zip(endpoints['roots'], (-1, 1)):
            self.assert_encloses(root, value)

    def test_sine_roots_and_root_free_selector_boundary(self):
        search = isolate_boundary_roots(sp.sin(self.x)-sp.Rational(1, 2), self.x, (0, 4))
        self.assertTrue(search['search_complete'])
        self.assertEqual(len(search['roots']), 2)
        for root, value in zip(search['roots'], (sp.pi/6, 5*sp.pi/6)):
            lo, hi = map(sp.Rational, root['exact_bounds'])
            self.assertLessEqual(lo, value)
            self.assertGreaterEqual(hi, value)
        absent = isolate_boundary_roots(4-2*sp.sin(self.x), self.x, (-100, 100))
        self.assertTrue(absent['search_complete'])
        self.assertEqual(absent['roots'], [])
        self.assertEqual(absent['newton_checks'], [])
        self.assertEqual(len(absent['excluded_intervals']), 1)

    def test_subdivision_limit_preserves_unresolved_coverage(self):
        search = isolate_boundary_roots(self.x**2-1, self.x, (-2, 2), max_subdivisions=0)
        self.assertFalse(search['search_complete'])
        self.assertEqual(search['unresolved_intervals'][0]['exact_bounds'], ['-2', '2'])
        self.assertEqual(search['newton_checks'][0]['disposition'], 'UNRESOLVED')
        self.assertEqual(search['stop_reasons'], ['SUBDIVISION_LIMIT'])
        self.assertEqual(search['subdivision_limit'], 0)

    def test_internal_branch_switch_is_excluded_when_its_value_cannot_be_zero(self):
        graph = build_computation_graph('def f(x):\n return 1/(abs(x+2)-1)', {'x': 2}, 'f')
        result = apply_interval_newton(identify_critical_operations(graph), graph,
                                       {'x': (-4, 4)}, roots_only=True)
        search = result['boundary_searches'][1]
        self.assertTrue(search['search_complete'])
        self.assertEqual(len(search['roots']), 2)
        self.assert_encloses(search['roots'][0], -3)
        self.assert_encloses(search['roots'][1], -1)

    def test_multiple_root_and_identically_zero_equation_are_not_claimed_unique(self):
        search = isolate_boundary_roots(self.x**2, self.x, (-1, 1))
        self.assertFalse(search['search_complete'])
        self.assertEqual(search['roots'], [])
        self.assertEqual(search['stop_reasons'], ['WIDTH_LIMIT'])
        self.assertTrue(any(Fraction(item['exact_bounds'][0]) <= 0 <= Fraction(item['exact_bounds'][1])
                            for item in search['unresolved_intervals']))
        zero = isolate_boundary_roots(sp.S.Zero, self.x, (-1, 1))
        self.assertFalse(zero['search_complete'])
        self.assertEqual(zero['subdivisions'], 0)
        self.assertIn('not isolated', zero['unresolved_intervals'][0]['reason'])

    def test_timeout_retains_known_root_and_every_pending_interval(self):
        completed = 0
        def timeout(operation, **details):
            nonlocal completed
            if operation == 'newton.isolation_complete':
                completed += 1
                if completed == 4:
                    raise BudgetExceeded({'operation': operation})
        with patch.object(root_isolation, 'checkpoint', side_effect=timeout):
            search = isolate_boundary_roots(self.x**2-1, self.x, (-2, 2))
        self.assertFalse(search['search_complete'])
        self.assertEqual(len(search['roots']), 1)
        self.assertEqual(search['stop_reasons'], ['TIME_LIMIT'])
        self.assertLess(search['subdivisions'], search['subdivision_limit'])
        self.assertEqual(search['stopping_reason'], 'Time limit reached')
        self.assert_encloses(search['roots'][0], -1)
        self.assertEqual([item['exact_bounds'] for item in search['unresolved_intervals']],
                         [['-1', '0'], ['0', '1'], ['1', '2']])

    def test_invalid_search_limits(self):
        for kwargs in ({'max_subdivisions': -1}, {'max_subdivisions': 1.5},
                       {'max_seconds': 0}, {'max_iterations': 0}, {'tolerance': 0}):
            with self.assertRaises(ValueError):
                isolate_boundary_roots(self.x, self.x, (-1, 1), **kwargs)

    def test_full_workflow_uses_terminal_roots_for_safe_intervals_and_plot(self):
        graph = build_computation_graph('def f(x):\n return 1/(x*(x-2)*(x+50)*(x-75))', {'x': 1}, 'f')
        records = identify_critical_operations(graph)
        domains = {'x': (-100, 100)}
        result = apply_interval_newton(records, graph, domains, roots_only=True)
        self.assertEqual(len(result['boundary_searches']), 1)
        self.assertEqual(len(result['boundary_searches'][0]['roots']), 4)
        candidates = candidates_from_newton(result, domains)
        self.assertEqual(len(candidates['x']['intervals']), 5)
        for item in candidates['x']['intervals']:
            self.assertFalse(any(item['lower'] <= value <= item['upper'] for value in (-50, 0, 2, 75)))
        safe = apply_interval_newton(records, graph, domains, candidate_intervals=candidates)
        self.assertEqual(safe['status'], 'VERIFIED')
        self.assertEqual(len(safe['verified_intervals']['x']['intervals']), 5)
        data = boundary_plot.newton_plot_data({'newton_results': result}, domains)['x']
        self.assertEqual(len(data['enclosures']), 4)
        self.assertFalse(data['unresolved'])
        ui = MagicMock()
        ui.selectbox.return_value = 0
        ui.expander.return_value.open = False
        with patch.object(newton_results, 'st', ui):
            newton_results.render_newton_results(result)
        self.assertEqual(len(ui.dataframe.call_args_list[0].args[0]), 4)
        ui.metric.assert_not_called()
        ui.selectbox.assert_not_called()

    def test_incomplete_search_does_not_make_safe_candidates(self):
        graph = build_computation_graph('def f(x):\n return 1/(x*x-1)', {'x': 2}, 'f')
        result = apply_interval_newton(identify_critical_operations(graph), graph,
                                       {'x': (-2, 2)}, roots_only=True, max_subdivisions=0)
        self.assertFalse(result['search_complete'])
        self.assertEqual(candidates_from_newton(result, {'x': (-2, 2)})['x']['intervals'], [])
        data = boundary_plot.newton_plot_data({'newton_results': result}, {'x': (-2, 2)})['x']
        self.assertTrue(data['unresolved'])
        self.assertEqual(len(data['unresolved_intervals']), 1)
        chart = boundary_plot.make_boundary_chart('x', 2, (-2, 2), [],
                   unresolved_enclosures=[{'lower': -2, 'upper': 2, 'interval': '[-2, 2]', 'reason': 'Limit'}])
        self.assertTrue(any(layer['mark'].get('color') == '#f59e0b' for layer in chart.to_dict()['layer']))

    def test_conditional_sine_automatically_searches_x_and_p_and_shows_all_roots(self):
        source = '''import math
def conditional_sine(x, p):
    c = math.sin(x) - p
    if c >= 0:
        y = 1/c + min(3, 2*c)
    else:
        y = abs(c)
    return y
x = 2.0
p = 0.5
result = conditional_sine(x, p)
'''
        graph = build_computation_graph(source, {'x': 2.0, 'p': .5}, 'conditional_sine')
        result = apply_interval_newton(identify_critical_operations(graph), graph,
                                       {'x': (-100, 100), 'p': (-100, 100)}, roots_only=True)
        self.assertEqual(result['analyzed_inputs'], ['x', 'p'])
        self.assertTrue(result['search_complete'])
        self.assertEqual(len(result['boundary_searches']), 6)
        x_searches = [search for search in result['boundary_searches'] if search['input'] == 'x']
        p_searches = [search for search in result['boundary_searches'] if search['input'] == 'p']
        self.assertEqual([len(search['roots']) for search in x_searches], [63, 63, 0])
        self.assertEqual([len(search['roots']) for search in p_searches], [1, 1, 1])
        self.assertFalse(x_searches[0]['reused_search'])
        self.assertTrue(x_searches[1]['reused_search'])
        self.assertIsNot(x_searches[0]['roots'], x_searches[1]['roots'])
        for search, exact in zip(p_searches, (sp.sin(2), sp.sin(2), sp.sin(2)-sp.Rational(3, 2))):
            lo, hi = map(sp.Rational, search['roots'][0]['exact_bounds'])
            self.assertLessEqual(lo, exact)
            self.assertGreaterEqual(hi, exact)
            self.assertEqual(search['fixed_inputs'], {'x': '2'})
        data = boundary_plot.newton_plot_data({'newton_results': result}, {'x': (-100, 100), 'p': (-100, 100)})
        self.assertEqual(set(data), {'x', 'p'})
        self.assertFalse(data['x']['unresolved'])
        self.assertFalse(data['p']['unresolved'])
        ui = MagicMock()
        ui.selectbox.return_value = 0
        ui.expander.return_value.open = False
        with patch.object(newton_results, 'st', ui):
            newton_results.render_newton_results(result)
        all_roots = ui.dataframe.call_args_list[0].args[0]
        self.assertEqual(len(all_roots), 129)
        self.assertEqual({row['Critical operation'] for row in all_roots},
                         {search['operation_expression'] for search in result['boundary_searches']})
        self.assertEqual({row['Input'] for row in all_roots}, {'x', 'p'})
        ui.selectbox.assert_not_called()

    def test_arbitrary_three_input_names_are_discovered_without_selection(self):
        graph = build_computation_graph('def f(alpha, beta, gamma):\n return 1/(alpha+2*beta-3*gamma)',
                                        {'alpha': 1, 'beta': 2, 'gamma': 1}, 'f')
        result = apply_interval_newton(identify_critical_operations(graph), graph,
                                       {name: (-10, 10) for name in graph['nominal_inputs']}, roots_only=True)
        self.assertEqual(result['analyzed_inputs'], ['alpha', 'beta', 'gamma'])
        self.assertTrue(result['search_complete'])
        for search, exact in zip(result['boundary_searches'], (-1, 1, Fraction(5, 3))):
            self.assertEqual(len(search['roots']), 1)
            self.assert_encloses(search['roots'][0], exact)

    def test_sidebar_does_not_request_a_root_variable(self):
        from UI import LeftSidePanel
        ui = MagicMock()
        ui.number_input.side_effect = lambda label, **options: options['value']
        ui.text_input.side_effect = lambda label, **options: options['value']
        ui.selectbox.return_value = 'Symbolic Differentiation'
        with patch.object(LeftSidePanel, 'st', ui):
            request = LeftSidePanel.render_left_side_panel('def f(alpha=1, beta=2):\n return 1/(alpha+beta)', 'example.py')[0]
        self.assertNotIn('root_variable', request)
        self.assertEqual(request['newton_seconds'], ANALYSIS_SECONDS)
        self.assertEqual(request['differentiation_method'], 'Symbolic Differentiation')
        self.assertEqual([call.args[0] for call in ui.selectbox.call_args_list], ['Derivative method'])

    def test_wrapper_forwards_configured_time_limit_and_reports_it(self):
        graph = build_computation_graph('def f(x):\n return abs(x)', {'x': 2}, 'f')
        result = apply_interval_newton(identify_critical_operations(graph), graph,
                                       {'x': (-4, 4)}, roots_only=True, max_seconds=7)
        search = result['boundary_searches'][0]
        self.assertEqual(search['time_limit_seconds'], 7)
        self.assertEqual(search['subdivision_limit'], MAX_SUBDIVISIONS)
        self.assertTrue(search['search_complete'])
        self.assertEqual(search['stopping_reason'], 'All intervals classified')
        ui = MagicMock()
        ui.selectbox.return_value = 0
        ui.expander.return_value.open = False
        with patch.object(newton_results, 'st', ui):
            newton_results.render_newton_results(result)
        self.assertEqual(ui.dataframe.call_args_list[0].args[0][0]['Root enclosure'], '[0, 0]')
        ui.metric.assert_not_called()

    def test_all_roots_retains_operations_sharing_a_boundary(self):
        graph = build_computation_graph('def f(x):\n return 1/x + 2/x', {'x': 2}, 'f')
        records = identify_critical_operations(graph)
        result = apply_interval_newton(records, graph, {'x': (-2, 2)}, roots_only=True)
        ui = MagicMock()
        with patch.object(newton_results, 'st', ui):
            newton_results.render_newton_results(result)
        rows = ui.dataframe.call_args.args[0]
        self.assertEqual(len(rows), 2)
        self.assertEqual([row['Critical operation'] for row in rows],
                         [record['operation_expression'] for record in records])
        self.assertEqual(rows[0]['Boundary equation'], rows[1]['Boundary equation'])
        self.assertEqual(rows[0]['Root enclosure'], rows[1]['Root enclosure'])

    def test_ui_explains_timeout_before_subdivision_limit(self):
        graph = build_computation_graph('def f(x):\n return 1/(x*x-1)', {'x': 2}, 'f')
        def timeout(operation, **details):
            if operation == 'newton.isolation' and details['subdivisions'] >= 1:
                raise BudgetExceeded({'operation': operation})
        with patch.object(root_isolation, 'checkpoint', side_effect=timeout):
            result = apply_interval_newton(identify_critical_operations(graph), graph,
                                           {'x': (-2, 2)}, roots_only=True)
        ui = MagicMock()
        ui.selectbox.return_value = 0
        ui.expander.return_value.open = False
        with patch.object(newton_results, 'st', ui):
            newton_results.render_newton_results(result)
        self.assertEqual(result['boundary_searches'][0]['subdivisions'], 1)
        self.assertIn('Time limit reached', ui.warning.call_args.args[0])
        ui.metric.assert_not_called()
        ui.selectbox.assert_not_called()
