"""Static program graphs with True/False selector paths and execution highlights.

Launch with: python -m streamlit run UI/streamlit_app.py
"""
from pathlib import Path
import runpy
import sys

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

st.set_page_config(page_title='Workflow inputs', page_icon=':material/input:',
                   layout='wide', initial_sidebar_state='expanded')
runpy.run_path(str(Path(__file__).with_name('UI_body.py')), run_name='__main__')
