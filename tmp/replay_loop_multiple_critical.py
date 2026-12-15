import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import replay_three_cases as r
r.CASES=[dict(key='01_conditional_sine_loop',source=Path(__file__).with_name('conditional_sine_loop_case.py').read_text(),nominal={'x':2.0,'p':0.5},domains={'x':['-10','10'],'p':['-10','10']},subdivisions=32)]
r.OUT=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/loop_multiple_critical')
r.main()
