"""Verification displays only proved vectors and plots statuses separately."""
from unittest import TestCase
from unittest.mock import MagicMock, patch

from UI.verified_boxes import box_plot_spec, render_verified_boxes


class VerifiedBoxViewTests(TestCase):
    def test_safety_only_or_missing_smoothness_is_never_green(self):
        checked = dict(boxes=[dict(box={'x': ['0', '1']}, status='CERTIFIED', nominal_path='YES',
                                  verified_region='CERTIFIED')])
        spec = box_plot_spec(checked, {'x': (0, 1)}, ['x'])
        self.assertEqual(spec['layer'][0]['data']['values'][0]['status'], 'Unknown')
        ui = MagicMock()
        with patch('UI.verified_boxes.st', ui):
            render_verified_boxes(checked, {'x': (0, 1)})
        ui.latex.assert_not_called()

    def test_division_marks_zero_as_excluded_not_verified(self):
        from PythonToComputationGraph import build_computation_graph
        from CriticalOperationDetection import identify_critical_operations
        from Apply_Interval_Newton_Method import apply_joint_interval_newton, verify_vector_boxes
        from Find_Cont_Diff_Interval.box_exclusion import interval_boxes_from_roots
        graph = build_computation_graph('def f(x0,x1):\n return x0/x1', {'x0': 2, 'x1': 1}, 'f')
        domains = {'x0': (-10, 10), 'x1': (-10, 10)}
        roots = apply_joint_interval_newton(identify_critical_operations(graph), graph, domains, roots_only=True)
        checked = verify_vector_boxes(graph, interval_boxes_from_roots(roots, domains, '0.000001'))
        spec = box_plot_spec(checked, domains, ['x0', 'x1'])
        import altair as alt
        alt.LayerChart.from_dict(spec, validate=True)
        boxes = spec['layer'][1]['data']['values']
        self.assertTrue(all(row['top'] < 0 or row['bottom'] > 0 for row in boxes))
        exclusion = spec['layer'][2]['data']['values'][0]
        self.assertEqual(exclusion['status'], 'Excluded (not verified)')
        self.assertEqual((exclusion['bottom'], exclusion['top']), (-1e-6, 1e-6))
        marker = next(layer for layer in spec['layer'] if layer['mark']['type'] == 'rule')
        self.assertEqual(marker['data']['values'][0]['center'], 0)
        self.assertIn('x1 = 0: excluded, not verified', marker['data']['values'][0]['label'])
        self.assertEqual(marker['mark']['strokeDash'], [6, 4])

    def test_projected_exclusion_does_not_hide_valid_other_coordinates(self):
        checked = dict(boxes=[], excluded_neighborhoods=[
            {'x': ['-1', '1'], 'y': ['-1', '1'], 'z': ['-1/10', '1/10']}])
        spec = box_plot_spec(checked, {'x': (-1, 1), 'y': (-1, 1), 'z': (-1, 1)}, ['x', 'y'])
        self.assertEqual(len(spec['layer']), 2)

    def test_one_dimensional_exclusion_gets_visible_tick_at_zero(self):
        checked = dict(boxes=[], excluded_neighborhoods=[{'x': ['-1/1000000', '1/1000000']}])
        spec = box_plot_spec(checked, {'x': (-10, 10)}, ['x'])
        import altair as alt
        alt.LayerChart.from_dict(spec, validate=True)
        self.assertEqual(spec['layer'][-1]['mark']['type'], 'tick')
        self.assertEqual(spec['layer'][-1]['data']['values'][0]['center'], 0)

    def test_safety_and_nominal_path_are_displayed_separately(self):
        checked = dict(boxes=[dict(box={'x': ['-2', '-1'], 'p': ['0', '1']},
                                 status='CERTIFIED', nominal_path='NO', contains_nominal=False,
                                 reason='All pieces proved.', nominal_path_reason='Another branch is taken.'),
                              dict(box={'x': ['0', '1'], 'p': ['0', '1']}, status='UNSAFE', nominal_path='UNKNOWN')])
        ui = MagicMock()
        with patch('UI.verified_boxes.st', ui):
            render_verified_boxes(checked, {'x': (-2, 1), 'p': (0, 1)})
        rows = ui.dataframe.call_args.args[0]
        self.assertEqual(rows[0]['Safety'], 'Verified')
        self.assertEqual(rows[0]['Nominal path'], 'No')
        self.assertEqual(rows[0]['Contains nominal?'], 'No')
        self.assertEqual(rows[1]['Safety'], 'Unsafe')
        plot = ui.vega_lite_chart.call_args.kwargs['spec']['layer'][1]
        self.assertEqual([row['status'] for row in plot['data']['values']], ['Unknown', 'Unsafe'])
        self.assertEqual(plot['encoding']['color']['scale']['domain'], ['Verified', 'Unsafe', 'Unknown'])

    def test_division_is_displayed_in_one_vector_with_commas(self):
        from UI.vector_results import interval_vector_latex
        boxes = [dict(box={'x0': ['-10', '10'], 'x1': ['-10', '-1/1000000']}),
                 dict(box={'x0': ['-10', '10'], 'x1': ['1/1000000', '10']})]
        vectors = interval_vector_latex(boxes, ['x0', 'x1'])
        self.assertEqual(len(vectors), 1)
        self.assertIn(r'[-10, -0.000001],\quad [0.000001, 10]', vectors[0])
        self.assertNotIn(r'\cup', vectors[0])

    def test_coupled_diagonal_boxes_are_not_combined_into_unsafe_cross_products(self):
        from UI.vector_results import interval_vector_latex
        boxes = [dict(box={'x': ['-2', '-1'], 'y': ['-2', '-1']}),
                 dict(box={'x': ['1', '2'], 'y': ['1', '2']})]
        self.assertEqual(len(interval_vector_latex(boxes, ['x', 'y'])), 2)

    def checked(self):
        return dict(boxes=[dict(box={'x': ['-2', '-1/10'], 'p': ['-1', '1']}, status='CERTIFIED', smoothness='YES', nominal_path='YES'),
                           dict(box={'x': ['1/10', '2'], 'p': ['-1', '1']}, status='UNKNOWN')])

    def test_graph_uses_box_rectangles_and_separate_verification_statuses(self):
        spec = box_plot_spec(self.checked(), {'x': (-2, 2), 'p': (-1, 1)}, ['x', 'p'])
        import altair as alt
        alt.LayerChart.from_dict(spec, validate=True)
        rectangles = spec['layer'][1]
        self.assertEqual(rectangles['mark']['type'], 'rect')
        self.assertEqual([row['status'] for row in rectangles['data']['values']], ['Verified', 'Unknown'])
        self.assertEqual(rectangles['data']['values'][0]['upper'], -0.1)
        self.assertEqual(rectangles['encoding']['x']['title'], 'x')
        self.assertEqual(rectangles['encoding']['y']['title'], 'p')

    def test_only_verified_boxes_are_shown_as_verified_vectors(self):
        ui = MagicMock()
        with patch('UI.verified_boxes.st', ui):
            render_verified_boxes(self.checked(), {'x': (-2, 2), 'p': (-1, 1)})
        ui.latex.assert_called_once()
        ui.vega_lite_chart.assert_called_once()
        ui.json.assert_not_called()

    def test_unverified_boxes_are_never_presented_as_verified(self):
        ui = MagicMock()
        checked = dict(boxes=[self.checked()['boxes'][1]])
        with patch('UI.verified_boxes.st', ui):
            render_verified_boxes(checked, {'x': (-2, 2), 'p': (-1, 1)})
        ui.latex.assert_not_called()
        ui.info.assert_called_with('No interval box was verified.')
        ui.vega_lite_chart.assert_called_once()

    def test_single_input_plot_uses_interval_segments(self):
        spec = box_plot_spec(dict(boxes=[dict(box={'x': ['1', '2']}, status='CERTIFIED')]),
                             {'x': (0, 3)}, ['x'])
        self.assertEqual(spec['layer'][0]['mark']['type'], 'rule')

    def test_higher_dimensional_plot_is_labelled_as_projection(self):
        checked = dict(boxes=[dict(box={'x': ['1', '2'], 'p': ['3', '4'], 'z': ['5', '6']}, status='CERTIFIED')])
        ui = MagicMock()
        ui.selectbox.side_effect = ['x', 'z']
        with patch('UI.verified_boxes.st', ui):
            render_verified_boxes(checked, {'x': (0, 3), 'p': (0, 5), 'z': (0, 7)})
        self.assertIn('all 3 inputs', ui.caption.call_args.args[0])
        spec = ui.vega_lite_chart.call_args.kwargs['spec']
        self.assertEqual(spec['layer'][1]['encoding']['y']['title'], 'z')
