import math

def calc_metrics(ang, ref, scale, base, adj, level, weight, time, val):
    diff = math.sin(ang) - ref
    if diff > 0:
        resp = 1 / diff + min(3, 2 * diff)
    else:
        resp = abs(diff)
    norm = 1 + abs(val - level)
    ratio = (diff + val) / norm
    if ratio > 1:
        ratio = ratio - 1
    quad = base * base + diff - adj
    part = (base + diff) / (1 + max(adj, weight))
    total = (quad + part) * scale - ref
    adjust = (total - ratio) / (1 + abs(weight))
    trend = adjust * time + resp
    if trend >= 0:
        nonlin = trend + math.sqrt(weight * abs(quad))
    else:
        nonlin = abs(trend) + part
    stable = (nonlin + norm) / (1 + abs(total))
    score = stable * (scale + base) - adj * level
    return (resp, norm, ratio, quad, part, total,
            adjust, trend, nonlin, stable, score)

ang = 2.0
ref = 0.5
scale = 2.0
base = 3.0
adj = 1.0
level = 4.0
weight = 5.0
time = 6.0
val = 7.0
result = calc_metrics(ang, ref, scale, base, adj, level, weight, time, val)
print(result)
