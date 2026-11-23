"""Review and edit the personal data used to build résumés."""

import hashlib
import http.client

import streamlit as st

from inventory import read_inventory
from resume_import import FIELDS, LISTS, NAMES, SINGLE, extract_entries, extract_text, merge_values, read_profile, records, save_record

st.title("Saved résumé data")
if notice := st.session_state.pop("data_saved_notice", None):
    st.success(notice)
try:
    profile, profile_version = read_profile()
    inventory, inventory_version = read_inventory()
except (OSError, ValueError) as exc:
    st.error(f"Could not read saved data. {exc}")
    st.stop()


def display_name(section, row):
    if section == "experience":
        return " · ".join(filter(None, [row.get("role"), row.get("organization")])) or "Experience entry"
    first = next(iter(FIELDS[section]))
    return row.get(first) or NAMES[section]


mode = st.radio("Choose a task", ["Edit saved data", "Import a résumé"], horizontal=True)
suggested = {}
edit_key = "saved"
if mode == "Import a résumé":
    uploaded = st.file_uploader("Upload a résumé", type=["pdf", "docx", "txt"])
    raw = ""
    document = "paste"
    if uploaded:
        content = uploaded.getvalue()
        document = hashlib.sha256(content).hexdigest()
        try:
            raw = extract_text(uploaded.name, content)
        except ValueError as exc:
            st.warning(str(exc))
    source = st.text_area("Résumé text", raw, height=210, key=f"source-{document}",
                          help="Check the text from your file or paste a résumé here.")
    digest = hashlib.sha256(source.encode()).hexdigest()
    if st.button("Extract details", type="primary", disabled=not source.strip()):
        try:
            with st.spinner("Reading résumé details with local Ollama…"):
                entries = extract_entries(source)
        except (ValueError, OSError, http.client.HTTPException) as exc:
            st.warning(f"Automatic extraction could not finish. {exc} You can enter an item below using the source text.")
        else:
            st.session_state["resume_extraction"] = (digest, entries)
            if not entries:
                st.info("No source-backed fields were found. Choose a section and enter an item below.")
    if not source.strip():
        st.stop()
    stored = st.session_state.get("resume_extraction")
    entries = stored[1] if stored and stored[0] == digest else []
    st.subheader("Review an item to save")
    if entries:
        def entry_name(idx):
            if idx is None:
                return "Enter another item manually"
            kind, row = entries[idx]
            return f"{idx + 1}. {NAMES[kind]} · {display_name(kind, row)}"
        selected = st.selectbox("Extracted item", [*range(len(entries)), None], format_func=entry_name, key=f"entry-{digest}")
    else:
        selected = None
    edit_key = f"import-{digest}-{selected}"
    if selected is not None:
        section, suggested = entries[selected]
    else:
        section = st.selectbox("Section", list(FIELDS), format_func=NAMES.get, key="import-section")
else:
    section = st.selectbox("Section", list(FIELDS), format_func=NAMES.get, key="saved-section")

if pending := st.session_state.pop("new_data_target", None):
    target_key, target_index = pending
    st.session_state[target_key] = target_index
rows = records(section, profile, inventory)
if section in SINGLE:
    index = 0
else:
    choices = [*range(len(rows)), None]
    def row_label(idx):
        return "Add a new entry" if idx is None else display_name(section, rows[idx])
    default = 0
    if mode == "Import a résumé":
        name = display_name(section, suggested).casefold()
        default = next((i for i, row in enumerate(rows) if display_name(section, row).casefold() == name), len(rows))
    target_key = f"target-{edit_key}-{section}"
    if target_key not in st.session_state:
        st.session_state[target_key] = choices[default]
    index = st.selectbox("Save to" if mode == "Import a résumé" else "Saved entry", choices,
                         index=None, format_func=row_label, key=target_key)
original = rows[index] if index is not None else {}
applied = st.session_state.get("applied_resume_items", set())
values = merge_values(section, original, {} if (edit_key, section, index) in applied else suggested)
version = inventory_version if section in {"projects", "skills"} else profile_version
with st.form(f"data-editor-{edit_key}-{section}-{index}-{version}"):
    edited = {}
    for key, label in FIELDS[section].items():
        if key in LISTS:
            edited[key] = st.text_area(label, values[key], help="Enter one item per line.")
        else:
            edited[key] = st.text_input(label, values[key])
    submitted = st.form_submit_button("Save to résumé data", type="primary")

if submitted:
    try:
        save_record(section, index, edited, profile, inventory, profile_version, inventory_version)
    except (ValueError, OSError) as exc:
        st.error(str(exc))
    else:
        st.session_state["data_saved_notice"] = f"Saved changes to {NAMES[section].lower()}. They will be used for your next personal résumé."
        # Newly created entries become the edit target after saving.
        saved_index = index
        if index is None:
            saved_index = len(records(section, profile, inventory)) - 1
            st.session_state["new_data_target"] = (f"target-{edit_key}-{section}", saved_index)
        if suggested:
            st.session_state["applied_resume_items"] = applied | {(edit_key, section, saved_index)}
        st.rerun()
