"""Coupled output structure survives nominal values, branches and static cycles."""
import json
import unittest

from PythonToComputationGraph import build_computation_graph, build_program_graph


class VectorEquationGraphTests(unittest.TestCase):
    def test_coupled_equations_keep_zero_valued_input_dependencies(self):
        source = 'def f(x, y):\n a = x*y\n return a-1, x+y, 3'
        graphs = [build_computation_graph(source, {'x': 0, 'y': 2}, 'f'),
                  build_program_graph(source, ['x', 'y'], 'f')]
        for graph in graphs:
            with self.subTest(representation=graph['representation']):
                system, = graph['equation_systems']
                self.assertEqual(system['input_names'], ['x', 'y'])
                self.assertEqual(system['outputs'], graph['outputs'])
                self.assertEqual(system['shape'], [3, 2])
                self.assertFalse(system['is_square'])
                self.assertEqual([c['data_input_dependencies'] for c in system['components']],
                                 [['x', 'y'], ['x', 'y'], []])
                json.dumps(graph)

    def test_branch_returns_are_alternative_square_systems(self):
        source = ('def f(x, y):\n if x > 0:\n  return y, y*y\n'
                  ' return x+y, x-y')
        static = build_program_graph(source, ['x', 'y'], 'f')
        self.assertEqual(len(static['equation_systems']), 2)
        for system in static['equation_systems']:
            self.assertTrue(system['is_square'])
            self.assertEqual(system['shape'], [2, 2])
        nominal = build_computation_graph(source, {'x': 1, 'y': 2}, 'f')
        system, = nominal['equation_systems']
        component = system['components'][0]
        self.assertEqual(component['data_input_dependencies'], ['y'])
        self.assertEqual(component['input_dependencies'], ['x', 'y'])

    def test_static_loop_propagates_loop_carried_dependencies(self):
        source = ('def f(x, y):\n a = x\n b = 0\n for i in range(2):\n'
                  '  b = a\n  a = y\n return b, a')
        graph = build_program_graph(source, ['x', 'y'], 'f')
        system, = graph['equation_systems']
        self.assertEqual(system['components'][0]['data_input_dependencies'], ['x', 'y'])

    def test_scalar_compatibility_and_script_output_order(self):
        scalar = build_computation_graph('def f(x):\n return x*x', {'x': 2}, 'f')
        self.assertEqual(scalar['equation_systems'][0]['shape'], [1, 1])
        source = 'x = 1\ny = 2\nf1 = x+y\nf2 = x-y'
        for graph in [build_computation_graph(source, {'x': 1, 'y': 2}),
                      build_program_graph(source, ['x', 'y'])]:
            system, = graph['equation_systems']
            self.assertEqual(system['outputs'], graph['outputs'])
            self.assertEqual(system['shape'], [2, 2])


if __name__ == '__main__':
    unittest.main()
