"""Symbolic zero surfaces with node references for downstream verification."""
from itertools import combinations


def construct_boundaries(rule, operands, nodes):
    """Return B_i descriptions, never numeric root or safety certificates.

    Node references are occurrence-specific. Pairwise min/max ties are a
    conservative candidate set: not every pairwise tie is an active selector.
    Integer-indexed families require further treatment by a verifier.
    """
    def boundary(expression, references, note=''):
        return {'expression': expression, 'operand_node_ids': list(references),
                'relation': '= 0', 'note': note}

    first = operands[0]
    if rule == 'argument_zero':
        return [boundary(first, [first])]
    if rule == 'denominator_zero':
        return [boundary(operands[1], [operands[1]])]
    if rule == 'operand_ties':
        from ExecutionTracing.runtime import current_limits
        if len(operands)*(len(operands)-1)//2>current_limits().family_size:
            raise ValueError('Selector boundary count exceeds resource limit.')
        return [boundary(f'{a} - {b}', [a,b], 'Candidate selector/comparison surface.')
                for a,b in combinations(operands, 2)]
    if rule == 'logarithm':
        result = [boundary(first, [first])]
        if len(operands) == 2:
            base = operands[1]
            result += [boundary(base,[base]), boundary(f'{base} - 1',[base])]
        return result
    if rule == 'unit_interval':
        return [boundary(f'{first} - 1',[first]), boundary(f'{first} + 1',[first])]
    if rule == 'tangent_poles':
        return [boundary(f'{first} - (pi/2 + k*pi)',[first],'k is any integer.')]
    if rule == 'trunc_integer_crossing':
        return [boundary(f'{first} - k',[first],'k is any nonzero integer; trunc is smooth at zero.')]
    if rule == 'integer_crossing':
        return [boundary(f'{first} - k',[first],'k is any integer.')]
    if rule in ('floor_division','remainder'):
        second = operands[1]
        return [boundary(second,[second]),
                boundary(f'{first} - k*{second}',[first,second], 'k is any integer; denominator must be nonzero.')]
    if rule == 'power':
        exponent = operands[1]
        value = nodes[exponent]['value']
        variable = nodes[exponent]['kind'] != 'constant'
        if value < 0 or int(value) != value or variable:
            return [boundary(first,[first], 'Variable/noninteger powers require separate domain analysis.')]
        return []
    raise ValueError(f'Unknown boundary rule: {rule}')
