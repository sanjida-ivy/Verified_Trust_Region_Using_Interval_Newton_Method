"""Reverse interval AD: seed output adjoint and accumulate backwards."""
from .ad_rules import build_tape, ZERO, ONE, rounded
from ExecutionTracing.runtime import checkpoint


def derivative_interval(expression, variable, box):
    tape, output = build_tape(expression, variable, box)
    adjoints = [ZERO for _ in tape]
    adjoints[output] = ONE
    for index in range(len(tape)-1, -1, -1):
        checkpoint('interval_ad.reverse')
        for ref, partial in zip(tape[index][2], tape[index][3]):
            adjoints[ref] = rounded(adjoints[ref]+adjoints[index]*partial)
    return next((adjoints[i] for i, item in enumerate(tape) if item[0] == variable), ZERO)
