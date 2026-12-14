from pathlib import Path
import replay_three_cases as runner

SPECS=[
 ('04_division.py','/',{'x0':2.0,'x1':2.0}),
 ('05_reciprocal.py','/',{'x':2.0}),
 ('06_reciprocal_product.py','/',{'x0':2.0,'x1':2.0}),
 ('08_branch_boundary.py','>',{'x':1.0,'T':0.5}),
 ('09_logarithm.py','log',{'x':2.0}),
 ('10_absolute_value.py','abs',{'x':-2.0}),
 ('14_minimum.py','min',{'x0':2.0,'x1':3.0}),
 ('15_maximum.py','max',{'x0':2.0,'x1':3.0}),
 ('17_sqrt.py','sqrt',{'x':4.0}),
]

if __name__=='__main__':
    runner.CASES=[dict(key=Path(name).stem,uploaded_filename=name,operation=op,
        title=Path(name).stem,source=(Path('E:/uploaded_python')/name).read_text(encoding='utf-8'),
        nominal=nominal,domains={key:['-10','10'] for key in nominal},subdivisions=16)
        for name,op,nominal in SPECS]
    runner.OUT=Path(r'D:/Thesis/Thesis_Report/report/listings/case_study_runs/uploaded_programs')
    runner.main()
