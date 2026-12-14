"""Independent numerical spot checks and exact sampled inverse checks."""
from fractions import Fraction
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mpmath as mp
import sympy as sp
from ExecutionTracing.runtime import Interval, elementary, monotone_function
from Apply_Interval_Newton_Method.vector_newton import inverse_enclosure

mp.mp.dps = 100
rng = random.Random(20261211)
def high(value):
    return mp.mpf(value.numerator)/value.denominator

checks = 0
failures = []
for name in ('sin','cos','exp','log','sqrt','atan','asin','acos','sinh','cosh','tanh'):
    for _ in range(12):
        endpoints = sorted([Fraction(rng.randrange(-400,401),100) for _ in range(2)])
        if name in ('asin','acos'):
            endpoints = [a/5 for a in endpoints]
        if name in ('log','sqrt'):
            endpoints = sorted([abs(a)+Fraction(1,10) for a in endpoints])
        box = Interval(*endpoints)
        bound = monotone_function(name,box) if name in ('exp','log','sqrt') else elementary(name,box)
        for value in (box.lo,box.mid,box.hi):
            actual = getattr(mp,name)(high(value))
            checks += 1
            if not high(bound.lo) <= actual <= high(bound.hi):
                failures.append(dict(function=name,point=str(value),bounds=[str(bound.lo),str(bound.hi)]))

matrix = [[Interval(Fraction(3)-Fraction(1,100),Fraction(3)+Fraction(1,100)) if i==j else
           Interval(Fraction(-1,100),Fraction(1,100)) for j in range(3)] for i in range(3)]
bound = inverse_enclosure(matrix)
inverse_checks = 0
for _ in range(20):
    sample = sp.Matrix([[sp.Rational(300+rng.randrange(-1,2),100) if i==j else
                        sp.Rational(rng.randrange(-1,2),100) for j in range(3)] for i in range(3)])
    inverse = sample.inv()
    for i in range(3):
        for j in range(3):
            value = Fraction(int(inverse[i,j].p),int(inverse[i,j].q))
            inverse_checks += 1
            if not bound[i][j].lo <= value <= bound[i][j].hi:
                failures.append(dict(matrix=str(sample),entry=[i,j]))

result = dict(elementary_point_checks=checks, exact_inverse_entry_checks=inverse_checks,
              failures=failures, scope='Spot checks corroborate arithmetic; they do not prove inclusion for all inputs.')
Path('tmp/interval_audit_arithmetic.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
