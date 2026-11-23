"""Resume Tailor's Streamlit entry point."""

import streamlit as st

st.set_page_config(page_title="Resume Tailor", page_icon="📄")

st.navigation([
    st.Page("resume_page.py", title="Tailor Resume", default=True),
    st.Page("projects_page.py", title="Projects & Skills", url_path="projects-and-skills"),
    st.Page("saved_data_page.py", title="Saved Résumé Data", url_path="saved-data"),
    st.Page("history_page.py", title="Application History", url_path="history"),
]).run()
