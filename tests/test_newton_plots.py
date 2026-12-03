import unittest
from unittest.mock import MagicMock, patch

from UI import boundary_plot
from Apply_Interval_Newton_Method import apply_interval_newton
from PythonToComputationGraph import build_computation_graph
from CriticalOperationDetection import identify_critical_operations
from Find_Cont_Diff_Interval.differentiable_interval import candidates_from_newton


class NewtonPlotTests(unittest.TestCase):
    def test_combined_curve_uses_final_simulation_output(self):
        graph = build_computation_graph('def f(x):\n return 1/abs(x+2)+10', {'x': 1}, 'f')
        domains = {'x': (-1, 3)}
        roots = apply_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        chart = boundary_plot.make_combined_root_chart(roots, nominal_graph=graph,
                                                       nominal={'x': 1}, domains=domains)
        spec = chart.to_dict()
        data = spec['layer'][1]['data']
        rows = data['values'] if 'values' in data else spec['datasets'][data['name']]
        nominal = next(row for row in rows if row['value'] == 1)
        self.assertAlmostEqual(nominal['output'], 10+1/3)
        self.assertEqual(nominal['Boundary'], 'Simulation final output')

    def test_differentiable_results_show_all_regions_not_only_nominal(self):
        from UI import newton_results
        graph = build_computation_graph('def f(x):\n return 1/(x*x-1)', {'x': 2}, 'f')
        records = identify_critical_operations(graph)
        domains = {'x': (-3, 3)}
        roots = apply_interval_newton(records, graph, domains, roots_only=True)
        candidates = candidates_from_newton(roots, domains)
        safe = apply_interval_newton(records, graph, domains, candidate_intervals=candidates)
        safe['mode'] = 'differentiable_intervals'
        ui = MagicMock()
        with patch.object(newton_results, 'st', ui):
            newton_results.render_newton_results(safe)
        rows = ui.dataframe.call_args.args[0]
        self.assertEqual(len(rows), 3)
        self.assertEqual(sum(row['Contains nominal input'] for row in rows), 1)
        self.assertEqual(ui.subheader.call_args.args[0], 'Continuously differentiable intervals')
        ui.expander.assert_not_called()

    def test_plots_follow_root_and_safe_region_steps(self):
        graph = build_computation_graph('def f(x):\n return abs(x-2)', {'x': 3}, 'f')
        records = identify_critical_operations(graph)
        domains = {'x': (0, 4)}
        roots = apply_interval_newton(records, graph, domains, roots_only=True)
        result = {'newton_results': roots}
        data = boundary_plot.newton_plot_data(result, domains)
        self.assertEqual(data['x']['points'], [2])
        self.assertFalse(data['x']['unresolved'])
        ui = MagicMock()
        with patch.object(boundary_plot, 'st', ui):
            boundary_plot.render_boundary_plots(result, {'x': 3}, domains, graph)
            root_spec = ui.altair_chart.call_args.args[0].to_dict()
            self.assertTrue(any(layer['mark']['type'] == 'point' for layer in root_spec['layer']))
            self.assertEqual(root_spec['layer'][1]['encoding']['y']['title'], 'f(x)')
            candidates = candidates_from_newton(roots, domains)
            result['safe_region_results'] = apply_interval_newton(records, graph, domains,
                                                                  candidate_intervals=candidates)
            boundary_plot.render_boundary_plots(result, {'x': 3}, domains, graph)
            safe_spec = ui.altair_chart.call_args.args[0].to_dict()
            self.assertTrue(any(layer['mark'].get('color') == '#16a34a' for layer in safe_spec['layer']))
            self.assertEqual(ui.altair_chart.call_count, 2)
            self.assertEqual(safe_spec['layer'][-4]['mark']['type'], 'rule')
            self.assertEqual(safe_spec['layer'][-4]['mark']['color'], '#16a34a')
            self.assertEqual(safe_spec['layer'][-3]['mark']['shape'], 'square')
            self.assertEqual(safe_spec['layer'][-2]['mark']['strokeDash'], [6, 4])
            self.assertEqual(safe_spec['layer'][-1]['mark']['color'], '#dc2626')
            self.assertEqual(safe_spec['layer'][-1]['encoding']['y']['value'], 12)
            self.assertIn('transform', safe_spec['layer'][-1])
            green_curves = [layer for layer in safe_spec['layer']
                            if layer['mark']['type'] == 'line' and layer['mark'].get('color') == '#16a34a']
            self.assertEqual(len(green_curves), 1)
            self.assertIn('transform', green_curves[0])

    def test_unresolved_boundary_is_flagged(self):
        result = {'newton_results': {'newton_checks': [
            {'input': 'x', 'root_verified': False, 'status': 'NOT_APPLICABLE'}]}}
        group = boundary_plot.newton_plot_data(result, {'x': (-1, 1)})['x']
        self.assertTrue(group['unresolved'])
        self.assertEqual(group['enclosures'], [])
