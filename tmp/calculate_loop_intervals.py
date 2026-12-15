import sys,json
from pathlib import Path
from fractions import Fraction
from decimal import Decimal,localcontext,ROUND_FLOOR,ROUND_CEILING
import sympy as sp
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from Apply_Interval_Newton_Method.vector_newton import box_intervals,evaluate_box
from ExecutionTracing.runtime import Interval
b=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/loop_multiple_critical');x,p=sp.symbols('x p');box=box_intervals({'x':('1.999','2.001'),'p':('.499','.501')});mapping={x:box['x'],p:box['p']};rows=[]
for k in range(2):
 c=evaluate_box(sp.sin(x+k*sp.Rational(Fraction.from_float(.1)))-p,mapping);two=Interval.point(2)*c;y=Interval.point(1)/c+two
 rows.append(dict(iteration=k+1,c=[str(c.lo),str(c.hi)],twoc=[str(two.lo),str(two.hi)],y=[str(y.lo),str(y.hi)]))
(b/'local_interval_calculations.json').write_text(json.dumps(rows,indent=2))
def dec(v,upper=False):
 with localcontext() as ctx:
  ctx.prec=200;f=Fraction(v);return str((Decimal(f.numerator)/Decimal(f.denominator)).quantize(Decimal('.000001'),rounding=ROUND_CEILING if upper else ROUND_FLOOR))
for r in rows:print(r['iteration'],{k:[dec(v[0]),dec(v[1],True)] for k,v in r.items() if isinstance(v,list)})
d=json.loads((b/'02_conditional_sine_loop_local.json').read_text());bounds=next(iter(d['result']['interval_verification']['boxes'][0]['certified_pieces'][0]['output_bounds'].values()));print('OUTPUT',dec(bounds[0]),dec(bounds[1],True))

