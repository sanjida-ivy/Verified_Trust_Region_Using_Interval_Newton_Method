"""Bounded nominal-path computation graph for scalar Python programs.

Uploaded source is interpreted, never imported or passed to exec/eval.
This records real-arithmetic nominal enclosures, not a whole-region certificate.
"""
import ast
import math
import operator
from .input_parser import extract_numeric_literal
from .operations import OPERATIONS
from .scalar_operations import identify_scalar_operation, evaluate_scalar_operation
from ExecutionTracing.path_recorder import PathRecorder
from ExecutionTracing.runtime import NominalValue, evaluate_call, mathematical_constant

class GraphConstructionError(ValueError):
    """Source cannot be represented by the supported scalar interpreter."""
_BINARY = {
    ast.Add: ('+', operator.add),
    ast.Sub: ('-', operator.sub),
    ast.Mult: ('*', operator.mul),
    ast.Div: ('/', operator.truediv),
    ast.Pow: ('**', operator.pow),
    ast.Mod: ('%', operator.mod),
    ast.FloorDiv: ('//', operator.floordiv),
}
_COMPARE = {
    ast.Lt: ('<', operator.lt),
    ast.LtE: ('<=', operator.le),
    ast.Gt: ('>', operator.gt),
    ast.GtE: ('>=', operator.ge),
    ast.Eq: ('==', operator.eq),
    ast.NotEq: ('!=', operator.ne),
}
_CALLS = OPERATIONS.keys() - {'relu', '%'}

class _FunctionReturn(Exception):

    def __init__(self, nodes):
        self.nodes = nodes


def return_components(statement):
    """Keep tuple containers out of the scalar arithmetic graph."""
    value = statement.value
    if isinstance(value, ast.Tuple):
        if not value.elts or any(isinstance(item, (ast.Tuple, ast.List, ast.Starred)) for item in value.elts):
            raise GraphConstructionError(f'Line {statement.lineno}: Return a nonempty flat tuple of scalar expressions.')
        return [(f'return[{index}]', item) for index, item in enumerate(value.elts)]
    return [('return', value)]

class _LoopBreak(Exception):
    pass

class _LoopContinue(Exception):
    pass

class ComputationGraphBuilder:
    """Evaluate supported statements and retain their data dependencies."""

    def __init__(self, source, max_steps, max_nodes):
        self.source = source
        self.max_steps = max_steps
        self.max_nodes = max_nodes
        self.steps = 0
        self.recorder = PathRecorder()
        self.record_execution = True
        self.nodes = []
        self.nominal_values = {}
        self.edges = []
        self.execution_path = []
        self.variable_nodes = {}
        self.active_conditions = []
        self.source_segments = {}
        self.math_aliases, self.call_aliases = ({'math'}, {})

    def raise_source_error(self, node, reason):
        raise GraphConstructionError(f"Line {getattr(node, 'lineno', 0)}: {reason}")

    def check_execution_budget(self):
        from ExecutionTracing.runtime import checkpoint
        checkpoint('nominal.statement', steps=self.steps, nodes=len(self.nodes))
        self.steps += 1
        if self.steps > self.max_steps:
            raise GraphConstructionError('Execution budget exhausted; check loop termination.')

    def create_graph_node(self, kind, label, numeric_value, dependencies=(), source_node=None):
        if len(self.nodes) >= self.max_nodes:
            raise GraphConstructionError('Graph node budget exhausted.')
        if type(numeric_value) is bool:
            display_value = numeric_value
            nominal_value = numeric_value
            bounds = NominalValue(int(numeric_value)).bounds()
        else:
            try:
                nominal_value = NominalValue(numeric_value)
                display_value = nominal_value.display()
                bounds = nominal_value.bounds()
            except (ArithmeticError, TypeError, ValueError) as error:
                raise GraphConstructionError(f'Nominal value unresolved: {error}') from error
        node_id = f'n{len(self.nodes)}'
        if source_node is not None and source_node not in self.source_segments:
            self.source_segments[source_node] = ast.get_source_segment(self.source, source_node)
        self.nodes.append({
            'id': node_id,
            'kind': kind,
            'label': label,
            'value': display_value,
            'nominal_bounds': bounds,
            'line': getattr(source_node, 'lineno', None),
            'expression': self.source_segments.get(source_node),
            'source_key': [getattr(source_node, 'lineno', None),
                           getattr(source_node, 'col_offset', None),
                           getattr(source_node, 'end_lineno', None),
                           getattr(source_node, 'end_col_offset', None), kind, label],
        })
        self.nominal_values[node_id] = nominal_value
        for position, parent in enumerate(dependencies):
            self.edges.append({'source': parent, 'target': node_id, 'kind': 'data', 'operand': position + 1})
        for guard in self.active_conditions:
            self.edges.append({'source': guard, 'target': node_id, 'kind': 'control', 'operand': None})
        if self.record_execution:
            self.recorder.record_operation(self.nodes[-1], dependencies)
        return node_id

    def get_node_value(self, node_id):
        return self.nominal_values[node_id]

    def evaluate_expression(self, node):
        try:
            return self._evaluate_expression(node)
        except (ValueError, ArithmeticError, TypeError) as cause:
            from ExecutionTracing.runtime import BudgetExceeded
            if isinstance(cause, BudgetExceeded):
                raise
            if getattr(cause, 'failed_operation', None):
                raise
            operation = None
            if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
                operation = _BINARY[type(node.op)][0]
            elif isinstance(node, ast.UnaryOp):
                operation = {ast.USub: '-', ast.UAdd: '+', ast.Not: 'not'}.get(type(node.op))
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    operation = identify_scalar_operation(node) or self.call_aliases.get(node.func.id, node.func.id)
                elif isinstance(node.func, ast.Attribute):
                    operation = node.func.attr
            if operation is None:
                raise
            raise self.operation_failure(node, operation, cause) from cause

    def operation_failure(self, node, operation, cause):
        error = GraphConstructionError(str(cause))
        error.failed_operation = {
            'operation': operation,
            'source_key': [node.lineno, node.col_offset, node.end_lineno, node.end_col_offset,
                           'operation', operation],
            'condition': ast.unparse(node),
            'reason': str(cause),
        }
        return error

    def _evaluate_expression(self, node):
        self.check_execution_budget()
        if isinstance(node, ast.Constant) and type(node.value) in (int, float, bool):
            return self.create_graph_node('constant', repr(node.value), node.value, source_node=node)
        if isinstance(node, ast.Name):
            if node.id not in self.variable_nodes:
                self.raise_source_error(node, f'Unknown variable {node.id!r}.')
            return self.variable_nodes[node.id]
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and (node.value.id in self.math_aliases) and (node.attr in ('pi', 'e', 'tau')):
            return self.create_graph_node('constant', f'math.{node.attr}', mathematical_constant(node.attr), source_node=node)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return self.evaluate_binary_operation(node)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not)):
            return self.evaluate_unary_operation(node)
        if isinstance(node, ast.Compare):
            return self.evaluate_comparison(node)
        if isinstance(node, ast.BoolOp):
            return self.evaluate_boolean_operation(node)
        if isinstance(node, ast.IfExp):
            return self.evaluate_conditional_expression(node)
        if isinstance(node, ast.Call):
            return self.evaluate_function_call(node)
        self.raise_source_error(node, f'Unsupported expression {type(node).__name__}; use scalar arithmetic.')

    def assign_variable(self, target, dependency, statement):
        if not isinstance(target, ast.Name):
            self.raise_source_error(target, 'Only scalar variable assignments are supported.')
        if target.id in self.math_aliases or target.id in self.call_aliases:
            self.raise_source_error(target, 'Shadowing imported math names is unsupported.')
        self.variable_nodes[target.id] = self.create_graph_node('assignment', target.id, self.get_node_value(dependency), (dependency,), statement)

    def execute_assignment(self, statement, overrides, initialized):
        """Replace only initial scalar literals selected as script inputs."""
        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
        pending_targets = []
        for target in targets:
            is_initial_input = (
                overrides is not None
                and isinstance(target, ast.Name)
                and target.id in overrides
                and target.id not in initialized
                and extract_numeric_literal(statement.value) is not None
            )
            if is_initial_input:
                initialized.add(target.id)
            else:
                pending_targets.append(target)

        if pending_targets:
            dependency = self.evaluate_expression(statement.value)
            for target in pending_targets:
                self.assign_variable(target, dependency, statement)

    def execute_statements(self, body, overrides=None, initialized=None):
        for node in body:
            self.check_execution_budget()
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self.register_math_import(node)
            elif isinstance(node, ast.FunctionDef):
                continue
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                continue
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                self.execute_assignment(node, overrides, initialized)
            elif isinstance(node, ast.AugAssign) and type(node.op) in _BINARY:
                if not isinstance(node.target, ast.Name) or node.target.id not in self.variable_nodes:
                    self.raise_source_error(node, 'Unknown augmented-assignment target.')
                a, b = (self.variable_nodes[node.target.id], self.evaluate_expression(node.value))
                label, operation = _BINARY[type(node.op)]
                if isinstance(node.op, ast.Pow) and abs(self.get_node_value(b)) > 1024:
                    self.raise_source_error(node, 'Exponent exceeds budget.')
                try:
                    value = operation(self.get_node_value(a), self.get_node_value(b))
                except (ValueError, ArithmeticError, TypeError) as cause:
                    from ExecutionTracing.runtime import BudgetExceeded
                    if isinstance(cause, BudgetExceeded):
                        raise
                    raise self.operation_failure(node, label, cause) from cause
                dependency = self.create_graph_node('operation', label, value, (a, b), node)
                self.assign_variable(node.target, dependency, node)
            elif isinstance(node, ast.If):
                test = self.evaluate_expression(node.test)
                self.recorder.record_branch(test, self.get_node_value(test), node.lineno)
                self.execution_path.append({
                    'line': node.lineno, 'kind': 'if',
                    'taken': bool(self.get_node_value(test)), 'condition': test,
                    'branches': {
                        'true': [ast.unparse(statement) for statement in node.body],
                        'false': [ast.unparse(statement) for statement in node.orelse],
                    },
                    'branch_syntax': {
                        'true': [ast.dump(statement, include_attributes=True) for statement in node.body],
                        'false': [ast.dump(statement, include_attributes=True) for statement in node.orelse],
                    },
                })
                self.active_conditions.append(test)
                try:
                    self.execute_statements(node.body if self.get_node_value(test) else node.orelse, overrides, initialized)
                finally:
                    self.active_conditions.pop()
            elif isinstance(node, (ast.For, ast.While)):
                self.execute_loop(node, overrides, initialized)
            elif isinstance(node, ast.Return):
                components = return_components(node)
                dependencies = [self.evaluate_expression(item) for _, item in components]
                outputs = [self.create_graph_node('output', label, self.get_node_value(dependency), (dependency,), node)
                           for (label, _), dependency in zip(components, dependencies)]
                raise _FunctionReturn(outputs)
            elif isinstance(node, ast.Break):
                self.recorder.record_event('break', line=node.lineno)
                raise _LoopBreak()
            elif isinstance(node, ast.Continue):
                self.recorder.record_event('continue', line=node.lineno)
                raise _LoopContinue()
            elif isinstance(node, ast.Assert):
                test = self.evaluate_expression(node.test)
                self.create_graph_node('assertion', 'assert', self.get_node_value(test), (test,), node)
                if not self.get_node_value(test):
                    self.raise_source_error(node, 'Nominal assertion failed.')
            elif isinstance(node, ast.Expr):
                self.evaluate_expression(node.value)
            elif isinstance(node, ast.Pass):
                pass
            else:
                self.raise_source_error(node, f'Unsupported statement {type(node).__name__}.')

    def register_math_import(self, node):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name != 'math':
                    self.raise_source_error(node, 'Only math imports are supported.')
                self.math_aliases.add(alias.asname or 'math')
        elif node.module == 'math' and node.level == 0:
            for alias in node.names:
                if alias.name not in _CALLS:
                    self.raise_source_error(node, 'Unsupported math import.')
                self.call_aliases[alias.asname or alias.name] = alias.name
        else:
            self.raise_source_error(node, 'Only math imports are supported.')

    def execute_loop(self, node, overrides, initialized):
        self.recorder.record_event('loop_enter', line=node.lineno)
        try:
            return self._execute_loop_body(node, overrides, initialized)
        finally:
            self.recorder.record_event('loop_exit', line=node.lineno)

    def _execute_loop_body(self, node, overrides, initialized):
        iterator, range_args = (None, [])
        if isinstance(node, ast.For):
            call = node.iter
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != 'range' or call.keywords:
                self.raise_source_error(node, 'For loops require range(...) and a scalar target.')
            range_args = [self.evaluate_expression(a) for a in call.args]
            self.recorder.record_event('range_bounds', line=node.lineno, operands=range_args)
            values = [self.get_node_value(a) for a in range_args]
            if any(int(v) != v for v in values):
                self.raise_source_error(node, 'Range bounds must be integral.')
            iterator = iter(range(*(int(v) for v in values)))
        iteration, broken = (0, False)
        while True:
            self.check_execution_budget()
            if iterator is not None:
                try:
                    numeric_value = next(iterator)
                except StopIteration:
                    break
                index = self.create_graph_node('iteration', 'range index', numeric_value, range_args, node)
                self.assign_variable(node.target, index, node)
                guard = index
            else:
                guard = self.evaluate_expression(node.test)
                self.recorder.record_branch(guard, self.get_node_value(guard), node.lineno, 'while')
                self.execution_path.append({'line': node.lineno, 'kind': 'while', 'taken': bool(self.get_node_value(guard)), 'condition': guard})
                if not self.get_node_value(guard):
                    break
            iteration += 1
            self.recorder.record_event('iteration', line=node.lineno, iteration=iteration,
                                       loop_type='for' if iterator is not None else 'while')
            self.execution_path.append({'line': node.lineno, 'kind': 'iteration', 'iteration': iteration})
            self.active_conditions.append(guard)
            try:
                self.execute_statements(node.body, overrides, initialized)
            except _LoopContinue:
                continue
            except _LoopBreak:
                broken = True
                break
            finally:
                self.active_conditions.pop()
                self.recorder.record_event('iteration_end', line=node.lineno, iteration=iteration)
        if not broken:
            self.recorder.record_event('loop_exhausted', line=node.lineno)
            self.execute_statements(node.orelse, overrides, initialized)

    def evaluate_binary_operation(self, node):
        left_node = self.evaluate_expression(node.left)
        right_node = self.evaluate_expression(node.right)
        label, operation = _BINARY[type(node.op)]
        left_value = self.get_node_value(left_node)
        right_value = self.get_node_value(right_node)
        if isinstance(node.op, ast.Pow) and abs(right_value) > 1024:
            self.raise_source_error(node, 'Exponent exceeds the supported budget.')
        from ExecutionTracing.runtime import checkpoint
        checkpoint('nominal.binary', line=node.lineno, operator=label, operands=(left_node,right_node))
        return self.create_graph_node(
            'operation', label, operation(left_value, right_value),
            (left_node, right_node), node,
        )

    def evaluate_unary_operation(self, node):
        operand_node = self.evaluate_expression(node.operand)
        unary_operators = {
            ast.USub: ('-', operator.neg),
            ast.UAdd: ('+', operator.pos),
            ast.Not: ('not', operator.not_),
        }
        label, operation = unary_operators[type(node.op)]
        result = operation(self.get_node_value(operand_node))
        return self.create_graph_node('operation', label, result, (operand_node,), node)

    def evaluate_comparison(self, node):
        a = self.evaluate_expression(node.left)
        comparisons = []
        for comparison_index, (op, right) in enumerate(zip(node.ops, node.comparators)):
            if type(op) not in _COMPARE:
                self.raise_source_error(node, 'Unsupported comparison.')
            b = self.evaluate_expression(right)
            label, operation = _COMPARE[type(op)]
            c = self.create_graph_node('comparison', label, operation(self.get_node_value(a), self.get_node_value(b)), (a, b), node)
            self.nodes[int(c[1:])]['comparison_index'] = comparison_index
            comparisons.append(c)
            if not self.get_node_value(c):
                break
            a = b
        if len(comparisons) == 1:
            return comparisons[0]
        return self.create_graph_node('comparison', 'comparison chain', all((self.get_node_value(c) for c in comparisons)), comparisons, node)

    def evaluate_boolean_operation(self, node):
        operands = []
        for child in node.values:
            a = self.evaluate_expression(child)
            operands.append(a)
            if isinstance(node.op, ast.And) and (not self.get_node_value(a)):
                break
            if isinstance(node.op, ast.Or) and self.get_node_value(a):
                break
        return self.create_graph_node('operation', 'and' if isinstance(node.op, ast.And) else 'or', self.get_node_value(operands[-1]), operands, node)

    def evaluate_conditional_expression(self, node):
        """Retain the predicate and chosen value, preserving Python laziness.

        Both source branches are recorded, but the inactive branch is never
        evaluated: it may contain undefined arithmetic on this nominal path.
        """
        test = self.evaluate_expression(node.test)
        branch = 'true' if self.get_node_value(test) else 'false'
        self.recorder.record_branch(test, self.get_node_value(test), node.lineno, 'conditional_expression')
        self.active_conditions.append(test)
        try:
            selected = self.evaluate_expression(node.body if self.get_node_value(test) else node.orelse)
            selection = self.create_graph_node('operation', 'conditional selection', self.get_node_value(selected), (test, selected), node)
            self.nodes[int(selection[1:])].update({
                'operation': 'select',
                'operands': [test, selected],
                'operand_roles': ['condition', branch + '_value'],
                'selected_branch': branch,
                'branches': {'true': ast.unparse(node.body), 'false': ast.unparse(node.orelse)},
                'branch_syntax': {
                    'true': ast.dump(node.body, include_attributes=True),
                    'false': ast.dump(node.orelse, include_attributes=True),
                },
                'branch_dependencies': {
                    branch_name: {
                        name.id: self.variable_nodes.get(name.id)
                        for name in ast.walk(expression) if isinstance(name, ast.Name)
                        and isinstance(name.ctx, ast.Load)
                        and name.id in self.variable_nodes
                    }
                    for branch_name, expression in [('true', node.body), ('false', node.orelse)]
                },
            })
            return selection
        finally:
            self.active_conditions.pop()

    def evaluate_function_call(self, node):
        operation = identify_scalar_operation(node)
        if operation is not None and node.func.id not in self.variable_nodes:
            return self.evaluate_scalar_call(node, operation)
        name = None
        if isinstance(node.func, ast.Name):
            if node.func.id in self.variable_nodes:
                self.raise_source_error(node, 'Calls through variables are unsupported.')
            name = self.call_aliases.get(node.func.id, node.func.id)
        elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and (node.func.value.id in self.math_aliases):
            name = node.func.attr
        if name not in _CALLS or node.keywords:
            self.raise_source_error(node, 'Supported calls are scalar math functions, abs, min, max, and pow; helper calls and keyword calls are unsupported.')
        if ((name in ('sqrt', 'asin', 'acos', 'floor', 'ceil', 'trunc') and len(node.args) != 1)
                or (name == 'log' and len(node.args) not in (1, 2))):
            self.raise_source_error(node, f'Invalid number of arguments to {name}.')
        if OPERATIONS[name].expand is not None:
            return self.evaluate_scalar_call(node, name)
        args = [self.evaluate_expression(a) for a in node.args]
        if name == 'pow' and len(args) >= 2 and (abs(self.get_node_value(args[1])) > 1024):
            self.raise_source_error(node, 'Exponent exceeds the supported budget.')
        from ExecutionTracing.runtime import checkpoint
        checkpoint('nominal.call', line=node.lineno, function=name, operands=args)
        try:
            result = evaluate_call(name, [self.get_node_value(a) for a in args])
        except ValueError as cause:
            from ExecutionTracing.runtime import ProvedViolation
            if name != 'sqrt' or not isinstance(cause, ProvedViolation):
                raise
            error = GraphConstructionError(str(cause))
            error.failed_operation = {
                'operation': 'sqrt',
                'source_key': [node.lineno, node.col_offset, node.end_lineno, node.end_col_offset,
                               'operation', 'sqrt'],
                'condition': f'{ast.unparse(node.args[0])} <= 0',
                'reason': 'Negative square-root argument: outside the real domain.',
            }
            raise error from cause
        return self.create_graph_node('operation', name, result, args, node)

    def evaluate_scalar_call(self, node, operation):
        """Create an explicit operation node with every ordered operand edge."""
        if node.keywords:
            self.raise_source_error(node, 'Scalar operations accept positional arguments only.')
        operands = [self.evaluate_expression(argument) for argument in node.args]
        values = [self.get_node_value(operand) for operand in operands]
        result = (None if operation in ('ceil', 'floor', 'trunc')
                  else evaluate_scalar_operation(operation, values))
        internal_start = len(self.nodes)
        self.record_execution = False
        try:
            selection = self.build_piecewise_operation(operation, operands)
        finally:
            self.record_execution = True
        if operation in ('ceil', 'floor', 'trunc'):
            result = int(self.get_node_value(selection))
        graph_node = self.create_graph_node('operation', operation, result, operands, node)
        self.edges.append({'source': selection, 'target': graph_node,
                           'kind': 'data', 'operand': len(operands) + 1})
        for internal_node in self.nodes[internal_start:-1]:
            internal_node['piecewise_owner'] = graph_node
        self.nodes[int(graph_node[1:])].update({
            'operation': operation,
            'operands': operands,
            'operand_roles': [f'argument {index + 1}' for index in range(len(operands))],
            'piecewise_result': selection,
        })
        return graph_node

    def build_piecewise_operation(self, operation, operands):
        """Instantiate the shared operation recipe with nominal values."""
        comparisons = {label: compare for label, compare in _COMPARE.values()}

        def constant(value):
            return self.create_graph_node('constant', str(value), value)

        def compare(relation, left, right):
            result = comparisons[relation](self.get_node_value(left), self.get_node_value(right))
            node_id = self.create_graph_node('comparison', relation, result, (left, right))
            if operation == 'floor' and self.nodes[int(right[1:])]['kind'] == 'operation':
                self.nodes[int(node_id[1:])]['rounding_boundary'] = True
            return node_id

        def negate(value):
            return self.create_graph_node('operation', '-', -self.get_node_value(value), (value,))

        def apply(label, arguments):
            values = [self.get_node_value(argument) for argument in arguments]
            functions = {'+': operator.add, '-': operator.sub, '//': operator.floordiv, '%': operator.mod,
                         'and': lambda left, right: left and right}
            result = functions[label](*values)
            node_id = self.create_graph_node('operation', label, result, arguments)
            self.nodes[int(node_id[1:])]['operands'] = list(arguments)
            if label == '%':
                self.nodes[int(node_id[1:])]['rounding_boundary'] = True
            return node_id

        return OPERATIONS[operation].expand(
            operands, constant, compare, negate, self.create_piecewise_selection, apply)

    def create_piecewise_selection(self, condition, true_value, false_value):
        """Create a selector with explicit condition, true, and false edges."""
        branch = 'true' if self.get_node_value(condition) else 'false'
        selected = true_value if branch == 'true' else false_value
        operands = [condition, true_value, false_value]
        selection = self.create_graph_node(
            'operation', 'piecewise selection', self.get_node_value(selected), operands)
        self.nodes[int(selection[1:])].update({
            'operation': 'select', 'operands': operands,
            'operand_roles': ['condition', 'true_value', 'false_value'],
            'selected_branch': branch,
        })
        return selection

def build_computation_graph(source, nominal_inputs, entry_point=None, max_steps=10000, max_nodes=2000):
    """Build the graph through the shared nominal execution pipeline."""
    from ExecutionTracing.nominal_executor import execute_with_nominal_inputs
    return execute_with_nominal_inputs(
        source, nominal_inputs, entry_point, max_steps=max_steps, max_nodes=max_nodes,
    )
