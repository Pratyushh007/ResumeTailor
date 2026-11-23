"""Browse the exact PDFs saved for previous applications."""

import sqlite3
from datetime import datetime

import streamlit as st

from local_store import application, applications, compact_history, delete_application

st.title("Application history")
if notice := st.session_state.pop("history_delete_notice", None):
    st.success(notice)
if st.session_state.pop("history_compaction_failed", False):
    st.info("SQLite will reuse the freed space. The database file could not be shrunk right now.")

try:
    records = applications()
except sqlite3.Error as exc:
    st.error(f"Could not open application history. {exc}")
    st.stop()
if not records:
    st.info("Build a PDF on Tailor Resume and select Save application to keep a copy here.")
    st.stop()


def label(record):
    when = datetime.fromisoformat(record["saved_at"]).astimezone().strftime("%d %b %Y, %H:%M")
    return " · ".join(filter(None, (record["company"], record["role"], when)))


labels = {record["id"]: label(record) for record in records}
key = st.selectbox("Saved application", list(labels), format_func=labels.get)
try:
    record = application(key)
except sqlite3.Error as exc:
    st.error(f"Could not open the saved application. {exc}")
    st.stop()
if record is None:
    st.rerun()

with st.popover("Delete saved application"):
    st.write("Permanently remove this saved PDF and its job description from Application History?")
    if st.button("Confirm delete", key=f"delete-application-{key}"):
        try:
            deleted = delete_application(key)
        except sqlite3.Error as exc:
            st.error(f"Could not delete the saved application. {exc}")
        else:
            st.session_state["history_delete_notice"] = "Saved application deleted." if deleted else "This application has already been removed."
            if deleted:
                try:
                    compact_history()
                except sqlite3.Error:
                    st.session_state["history_compaction_failed"] = True
            st.rerun()
with st.expander("Original job description"):
    st.text(record["job"])
st.pdf(record["pdf"], height=720)
st.download_button("Download saved PDF", record["pdf"], "resume.pdf", "application/pdf", on_click="ignore")
