import sys,json,math,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PythonToComputationGraph import build_computation_graph
base=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/loop_multiple_critical');source=Path(__file__).with_name('conditional_sine_loop_case.py').read_text();(base/'conditional_sine_loop.py').write_text(source)
g=build_computation_graph(source,{'x':2.,'p':.5},'conditional_sine');print('GRAPH KEYS',g.keys());(base/'nominal_graph.json').write_text(json.dumps(g,indent=2,default=str))
rows=[];x=2.;p=.5
for k in range(10):
 c=math.sin(x)-p;selected=min(3,2*c) if c>0 else None;y=1/c+selected if c>0 else abs(c)
 rows.append(dict(iteration=k+1,x=x,p=p,c=c,positive=c>0,min_selected=selected,y=y,break_taken=y>3.3))
 if y>3.3:break
 x+=.1
(base/'nominal_iterations.json').write_text(json.dumps(rows,indent=2));print(rows)
sys.path.insert(0,str(Path(__file__).resolve().parent));import replay_three_cases as r
r.CASES=[dict(key='02_conditional_sine_loop_local',source=source,nominal={'x':2.,'p':.5},domains={'x':['1.999','2.001'],'p':['0.499','0.501']},subdivisions=32)];r.OUT=base;r.main()
