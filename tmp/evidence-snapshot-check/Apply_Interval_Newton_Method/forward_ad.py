"""Forward interval AD: seed dx/dx=1 and propagate tangents."""
from .ad_rules import build_tape, ZERO, ONE, rounded
from ExecutionTracing.runtime import checkpoint


def derivative_interval(expression, variable, box):
    tape, output = build_tape(expression, variable, box)
    tangents = []
    for node, value, refs, partials in tape:
        checkpoint('interval_ad.forward')
        tangent = ONE if node == variable else ZERO
        for ref, partial in zip(refs, partials):
            tangent = rounded(tangent+partial*tangents[ref])
        tangents.append(tangent)
    return tangents[output]
