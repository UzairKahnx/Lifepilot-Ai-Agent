"""Streamlit Cloud entrypoint (Main file path = app.py).

Runs the full LifePilot Streamlit UI from streamlit_app.py.
"""

import runpy

runpy.run_path("streamlit_app.py", run_name="__main__")
