"""Local primitive status, separate from symbolic region boundaries.

An internal primitive's kink does not by itself prove a kink in the complete
program. Branch boundaries and nontrivial selector ties remain candidates.
"""
import ast
import math
from fractions import Fraction


class NominalClassifier:
    def __init__(self, graph):
        self.nodes = {node['id']: node for node in graph['nodes']}
        self.inputs = {}
        for edge in graph['edges']:
            if edge['kind'] == 'data':
                self.inputs.setdefault(edge['target'], []).append((edge['operand'], edge['source']))
        self.signatures = {}
        self.constant_cache = {}
        self.paths = list(graph.get('execution_path', []))
        self.paths.extend({'condition': node['operands'][0], 'branches': node['branches']}
                          for node in graph['nodes'] if node.get('branches') and node.get('operands'))

    def dependencies(self, node_id):
        return [source for _, source in sorted(self.inputs.get(node_id, []))]

    def signature(self, node_id):
        if node_id not in self.signatures:
            node = self.nodes[node_id]
            dependencies = self.dependencies(node_id)
            if node['kind'] in ('assignment', 'output') and len(dependencies) == 1:
                result = self.signature(dependencies[0])
            elif node['kind'] == 'constant':
                result = ('constant', node['value'])
            elif node['kind'] == 'input':
                result = ('input', node_id)
            else:
                result = (node['kind'], node.get('operation', node['label']),
                          tuple(self.signature(source) for source in dependencies))
            self.signatures[node_id] = result
        return self.signatures[node_id]

    def constant(self, node_id):
        if node_id not in self.constant_cache:
            node = self.nodes[node_id]
            self.constant_cache[node_id] = (node['kind'] != 'input' and
                all(self.constant(source) for source in self.dependencies(node_id)))
        return self.constant_cache[node_id]

    @staticmethod
    def status(critical, differentiable, message, explanation):
        return {'critical_at_nominal': critical,
                'nominal_differentiable': differentiable,
                'nominal_status': message,
                'boundary_explanation': explanation}

    def classify(self, operation, operands, node_id):
        bounds = [tuple(Fraction(v) for v in self.nodes[source]['nominal_bounds']) for source in operands]
        values = [lo if lo == hi else self.nodes[source]['value']
                  for source, (lo, hi) in zip(operands, bounds)]
        a = values[0]
        smooth = lambda reason: self.status(False, True, 'Differentiable locally', reason)
        boundary = lambda reason: self.status(True, False, 'Primitive is not differentiable at this boundary', reason)
        candidate = lambda reason: self.status(True, None, 'Boundary candidate; output differentiability unresolved', reason)
        # Never infer equality or a strict ordering from rounded display values.
        uncertain = any(lo != hi for lo, hi in bounds)
        if uncertain and operation in ('min', 'max', '<', '<=', '>', '>=', '==', '!='):
            possible = set(range(len(bounds)))
            if operation == 'min':
                threshold = min(hi for lo, hi in bounds)
                possible = {i for i, (lo, hi) in enumerate(bounds) if lo <= threshold}
            elif operation == 'max':
                threshold = max(lo for lo, hi in bounds)
                possible = {i for i, (lo, hi) in enumerate(bounds) if hi >= threshold}
            for i, (lo, hi) in enumerate(bounds):
                for j, (other_lo, other_hi) in enumerate(bounds[:i]):
                    if i not in possible or j not in possible:
                        continue
                    if max(lo, other_lo) <= min(hi, other_hi) and self.signature(operands[i]) != self.signature(operands[j]):
                        return candidate('Nominal enclosures overlap; a tie or switching surface cannot be resolved from display values.')
        if uncertain and operation in ('//', '%', 'pow', '**'):
            return candidate('The nominal enclosure does not resolve the exact power or integer-crossing boundary.')
        if uncertain and operation in ('abs', 'fabs', 'relu', 'truth test', '/', 'log', 'log10', 'asin', 'acos'):
            indices = [1] if operation == '/' else range(len(bounds))
            for index in indices:
                lo, hi = bounds[index]
                thresholds = (-1, 1) if operation in ('asin', 'acos') else ((0, 1) if index == 1 and operation == 'log' else (0,))
                if any(lo <= threshold <= hi for threshold in thresholds):
                    return candidate('The nominal enclosure touches a domain or switching boundary; exact status is unresolved.')
        if operation in ('abs', 'fabs', 'relu'):
            return (boundary('The primitive has a kink at argument zero.') if a == 0 else
                    smooth('The argument is away from the zero kink.'))
        if operation in ('min', 'max'):
            selected = min(values) if operation == 'min' else max(values)
            active = [source for source, value in zip(operands, values) if value == selected]
            signatures = {self.signature(source) for source in active}
            if len(signatures) == 1:
                return smooth('The extremum is unique, or tied selected operands are identical expressions. '
                              'Ties between unselected operands do not affect the result.')
            return candidate('Selected operands tie. Their local expressions or derivatives must be '
                             'compared before claiming the program output is nondifferentiable.')
        if operation == '/':
            return smooth('The denominator is nonzero.') if values[1] != 0 else boundary('Division by zero is outside the domain.')
        if operation in ('//', '%'):
            b = values[1]
            if b == 0:
                return boundary('A zero divisor is outside the domain.')
            # Use remainder instead of rounding a floating quotient near an integer.
            if a % b == 0:
                return boundary('The quotient crosses an integer: a = k*b. The divisor is nonzero.')
            return smooth('The divisor is nonzero and the quotient is away from integer crossings.')
        if operation in ('log', 'log10'):
            valid = a > 0 and (len(values) == 1 or (values[1] > 0 and values[1] != 1))
            return smooth('The argument is positive and any logarithm base is positive and not one.') if valid else boundary('Logarithm domain boundary or invalid base.')
        if operation in ('asin', 'acos'):
            return smooth('The argument is strictly between -1 and 1.') if -1 < a < 1 else boundary('At +/-1 there is no finite primitive derivative; outside this range the real function is undefined.')
        if operation == 'tan':
            if math.isfinite(a) and math.cos(a) != 0:
                return smooth('The represented argument is not an exact pole. Symbolic pi/2 + k*pi '
                              'boundaries are retained; floating approximations do not prove an exact pole.')
            return boundary('Tangent is undefined at its poles.')
        if operation in ('pow', '**'):
            exponent = values[1]
            if a > 0:
                return smooth('A positive base gives a smooth real power, including variable exponents.')
            fixed = self.constant(operands[1])
            if fixed and exponent == int(exponent) and (a != 0 or exponent >= 0):
                return smooth('The fixed integer power is smooth on a neighborhood of this base.')
            if a == 0:
                return candidate('Zero is a real-domain or derivative boundary for this power. '
                                 'A variable exponent or one-sided domain needs further analysis.')
            return candidate('A negative base with a variable/noninteger exponent has no general open real domain.')
        if operation in ('<', '<=', '>', '>=', '==', '!=', 'truth test'):
            tied = a == (0 if operation == 'truth test' else values[1])
            if len(operands) == 2 and self.signature(operands[0]) == self.signature(operands[1]):
                return smooth('Identical operands make this comparison constant.')
            if not tied:
                return smooth('The truth/comparison test is away from its switching surface.')
            for path in self.paths:
                if path.get('condition') != node_id:
                    continue
                branches = path.get('branches', {})
                def normalized(body):
                    text = '\n'.join(body) if isinstance(body, list) else body
                    return ast.dump(ast.parse(text or ''), include_attributes=False)
                if normalized(branches.get('true')) == normalized(branches.get('false')):
                    return self.status(False, None, 'Identical branch bodies; no output kink from this decision',
                                       'Both branch bodies are identical. The comparison switching surface '
                                       'alone does not make the output nondifferentiable.')
            return candidate('A switching surface is reached. Compare the two branch values and '
                             'derivatives before concluding the output is nondifferentiable.')
        return {}
