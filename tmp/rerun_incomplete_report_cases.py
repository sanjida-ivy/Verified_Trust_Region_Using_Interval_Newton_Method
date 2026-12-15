import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import replay_three_cases as r
base=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs')
selected={'04_division','06_reciprocal_product','08_branch_boundary','14_minimum','15_maximum','01_sine'}
for folder in ['uploaded_programs','simultaneous_three']:
 r.CASES=[{k:v for k,v in json.loads(p.read_text()).items() if k in ['key','source','nominal','domains','subdivisions']} for p in sorted((base/folder).glob('[0-9][0-9]_*.json')) if p.stem in selected]
 r.OUT=base/'algorithm1_parametric_replay'/folder
 r.main()
