"""The jobfinder web app: the job list and the Settings page.

Start it with `uv run jobfinder ui` from the project folder.
"""

from pathlib import Path

import streamlit as st

CONFIG_PATH = Path("config.yaml")
HERE = Path(__file__).parent

st.set_page_config(page_title="jobfinder", page_icon="🔎", layout="wide")
first_launch = not CONFIG_PATH.exists()  # No config yet: start on Settings.
page = st.navigation(
    [
        st.Page(HERE / "jobs_page.py", title="Jobs", icon="📋", default=not first_launch),
        st.Page(HERE / "settings_page.py", title="Settings", icon="⚙️", default=first_launch),
    ]
)
page.run()
