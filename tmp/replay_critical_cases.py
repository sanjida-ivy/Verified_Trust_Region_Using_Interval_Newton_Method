"""Run one report case per critical-registry entry, plus log-base and truth tests."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import replay_three_cases as runner

SPECS = [
 ('division','/', '1 / x','Division',1.0,('-1','2')),
 ('floor_division','//','x // 2','Floor division',0.5,('-1','2')),
 ('remainder','%','x % 2','Remainder',0.5,('-1','2')),
 ('sqrt','sqrt','math.sqrt(x)','Square root',1.0,('-1','2')),
 ('log','log','math.log(x)','Natural logarithm',1.0,('-1','2')),
 ('log10','log10','math.log10(x)','Base-ten logarithm',1.0,('-1','2')),
 ('abs','abs','abs(x)','Absolute value',1.0,('-1','2')),
 ('fabs','fabs','math.fabs(x)','Floating absolute value',1.0,('-1','2')),
 ('relu','relu','relu(x)','ReLU',1.0,('-1','2')),
 ('min','min','min(x, 0)','Minimum selector',1.0,('-1','2')),
 ('max','max','max(x, 0)','Maximum selector',1.0,('-1','2')),
 ('power','**','x ** 0.5','Power operator',1.0,('-1','2')),
 ('pow','pow','pow(x, 0.5)','Power function',1.0,('-1','2')),
 ('asin','asin','math.asin(x)','Inverse sine',0.25,('-0.5','0.5')),
 ('acos','acos','math.acos(x)','Inverse cosine',0.25,('-0.5','0.5')),
 ('tan','tan','math.tan(x)','Tangent',1.0,('0','2')),
 ('floor','floor','math.floor(x)','Floor',0.5,('-1','2')),
 ('trunc','trunc','math.trunc(x)','Truncation',0.5,('-1','2')),
 ('ceil','ceil','math.ceil(x)','Ceiling',0.5,('-1','2')),
 ('lt','<',None,'Strict less-than comparison',1.0,('-1','2')),
 ('le','<=',None,'Less-than-or-equal comparison',1.0,('-1','2')),
 ('gt','>',None,'Strict greater-than comparison',1.0,('-1','2')),
 ('ge','>=',None,'Greater-than-or-equal comparison',1.0,('-1','2')),
 ('eq','==',None,'Equality comparison',1.0,('-1','2')),
 ('ne','!=',None,'Inequality comparison',1.0,('-1','2')),
 ('log_base','log','math.log(2, x)','Logarithm with variable base',1.5,('0','2')),
 ('truth','truth test',None,'Scalar truth test',1.0,('-1','2')),
]

def main():
    cases=[]
    for i,(key,op,expr,title,nominal,bounds) in enumerate(SPECS,1):
        if expr is not None:
            source='import math\n\ndef f(x):\n    return '+expr+'\n'
        else:
            condition='x' if op=='truth test' else 'x '+op+' 0'
            source='def f(x):\n    if '+condition+':\n        return x + 1\n    else:\n        return x - 1\n'
        if key=='abs':
            source='def absolute_value(x):\n    result = abs(x)\n    return result\n\nx = -2.0\nresult = absolute_value(x)\n'
            nominal=-2.0
            bounds=('-10','10')
        cases.append(dict(key=f'{i:02d}_{key}',operation=op,title=title,source=source,
                    nominal={'x':nominal},domains={'x':list(bounds)},subdivisions=16))
    runner.CASES=cases
    runner.OUT=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/critical_operations')
    runner.main()

if __name__=='__main__':main()
