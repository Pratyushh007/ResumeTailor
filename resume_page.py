"""Local Streamlit interface for tailoring and exporting a resume."""

import http.client
import hashlib
import io
import sqlite3
from urllib.parse import urlsplit

import streamlit as st
from pypdf import PdfReader

from local_store import pinned_projects, save_application, save_pins
from match_review import match_review
from inventory import read_inventory, save_inventory
from github_import import draft_from_github
from render import compile_pdf, render_source
from tailor import MAX_BULLETS, MAX_BULLET_LENGTH, MAX_JOB_LENGTH, MAX_PROJECTS, SKILL_LIMITS, generate, load_data, project_evidence, redraft_bullet, select_project

st.title("Resume Tailor")

sample = st.sidebar.checkbox("Use sample profile", value=st.session_state.get("data_mode", False), key="select-profile")
use_ollama = st.sidebar.checkbox("Rewrite bullets with local Ollama", value=st.session_state.get("ai_preference", True),
                                 key="select-ai")
st.session_state["ai_preference"] = use_ollama
if st.session_state.get("data_mode") != sample:
    st.session_state.pop("draft", None)
    st.session_state.pop("pdf", None)
    st.session_state["data_mode"] = sample

try:
    profile, inventory, using_sample = load_data(sample)
except (OSError, ValueError) as exc:
    st.error(str(exc))
    st.stop()

if using_sample:
    st.info("You’re using the fictional sample profile.")

projects = {project["id"]: project for project in inventory["projects"]}
if using_sample:
    for project_id, facts in st.session_state.get("sample_extra_facts", {}).items():
        if project_id in projects:
            projects[project_id]["facts"].update(facts)
scope = "sample" if using_sample else "personal"
pin_key = f"pinned-{scope}"


def persist_pins():
    try:
        save_pins(scope, st.session_state[pin_key])
    except sqlite3.Error as exc:
        st.error(f"Could not save pinned projects. {exc}")


try:
    defaults = [key for key in pinned_projects(scope) if key in projects]
except sqlite3.Error as exc:
    st.error(f"Could not load pinned projects. {exc}")
    defaults = []
with st.expander("Pinned projects"):
    pins = st.multiselect("Always include in new drafts", list(projects), default=defaults,
                          format_func=lambda key: projects[key]["title"], max_selections=MAX_PROJECTS,
                          key=pin_key, on_change=persist_pins)

with st.form("job"):
    job = st.text_area("Job description", value=st.session_state.get("active_job", ""), height=220, max_chars=MAX_JOB_LENGTH,
                       placeholder="Paste the job description here")
    submitted = st.form_submit_button("Generate draft", type="primary")

if submitted:
    st.session_state.pop("draft", None)
    st.session_state.pop("pdf", None)
    try:
        with st.spinner("Tailoring your resume…"):
            st.session_state["draft"], st.session_state["note"] = generate(job, inventory, use_ollama)
            st.session_state["draft_inventory"] = inventory
            st.session_state["active_job"] = job.strip()
            generated = st.session_state["draft"]
            candidates = {item["project_id"]: item for item in generated["projects"]}
            ordered = list(dict.fromkeys([*pins, *candidates]))[:MAX_PROJECTS]
            for key in pins:
                if key not in candidates:
                    candidates[key] = select_project(projects[key], job)
            generated["projects"] = [candidates[key] for key in ordered]
            st.session_state["candidates"] = candidates
    except ValueError as exc:
        st.error(str(exc))
    else:
        st.session_state["revision"] = st.session_state.get("revision", 0) + 1

if "draft" not in st.session_state:
    st.stop()

draft = st.session_state["draft"]
revision = st.session_state["revision"]
if st.session_state.get("draft_inventory") != inventory or "candidates" not in st.session_state:
    st.warning("Your project inventory changed. Generate a new draft to continue.")
    st.stop()

st.subheader("Review projects and skills")
st.caption(st.session_state["note"])
order_key = f"project-order-{revision}"
if order_key not in st.session_state:
    st.session_state[order_key] = [item["project_id"] for item in draft["projects"]]
order = st.multiselect("Projects in resume order", list(projects),
                       format_func=lambda key: projects[key]["title"], max_selections=MAX_PROJECTS, key=order_key)
candidates = st.session_state["candidates"]
for key in order:
    if key not in candidates:
        candidates[key] = select_project(projects[key], st.session_state["active_job"])
draft["projects"] = [candidates[key] for key in order]


def move_project(index, offset):
    updated = list(st.session_state[order_key])
    target = index + offset
    updated[index], updated[target] = updated[target], updated[index]
    st.session_state[order_key] = updated


if pending := st.session_state.pop("bullet_replacement", None):
    widget_key, text = pending
    st.session_state[widget_key] = text

for selection in draft["projects"]:
    project_id = selection["project_id"]
    project = projects[project_id]
    with st.expander(project["title"], expanded=True):
        position = order.index(project_id)
        earlier, later = st.columns(2)
        earlier.button("Move earlier", key=f"up-{revision}-{project_id}", disabled=position == 0,
                       on_click=move_project, args=(position, -1))
        later.button("Move later", key=f"down-{revision}-{project_id}", disabled=position == len(order) - 1,
                     on_click=move_project, args=(position, 1))
        st.caption(", ".join(project["technologies"]))
        bullets = selection["bullets"]
        with st.popover("Add a project point"):
            url = project.get("link", {}).get("url", "")
            point_key = f"new-point-{revision}-{project_id}"
            if not using_sample and urlsplit(url).hostname in {"github.com", "www.github.com"}:
                suggestions_key = f"repo-points-{url}"
                if st.button("Find points from GitHub", key=f"find-{revision}-{project_id}"):
                    try:
                        with st.spinner("Reading the repository description and README…"):
                            repo_draft, _ = draft_from_github(url)
                        st.session_state[suggestions_key] = repo_draft
                    except (OSError, ValueError) as exc:
                        st.error(str(exc))
                if repo_draft := st.session_state.get(suggestions_key):
                    if not repo_draft["bullets"]:
                        st.info("This repository has too little documented detail. Enter a point below.")
                    for n, proposal in enumerate(repo_draft["bullets"]):
                        st.text(proposal["text"])
                        st.caption(" ".join(repo_draft["evidence"][k] for k in proposal["fact_ids"]))
                        if st.button("Use suggestion", key=f"suggest-{revision}-{project_id}-{n}"):
                            st.session_state[point_key] = proposal["text"]
            with st.form(f"add-point-{revision}-{project_id}", clear_on_submit=True):
                point = st.text_area("New project point", key=point_key, max_chars=MAX_BULLET_LENGTH,
                                     help="Describe one feature, contribution or verified result.").strip()
                slot = len(bullets)
                if slot >= MAX_BULLETS:
                    slot = st.selectbox("Replace in this draft", range(len(bullets)),
                                        index=len(bullets)-1, format_func=lambda n, items=tuple(b["text"] for b in bullets): items[n])
                add = st.form_submit_button("Add to sample draft" if using_sample else "Save point and use in draft")
            if add:
                if not point or len(point.splitlines()) != 1:
                    st.error("Enter one point on a single line.")
                elif any(b["text"].casefold() == point.casefold() for b in bullets):
                    st.info("This point is already in the draft.")
                else:
                    fact_id = next((k for k, v in project["facts"].items() if v == point),
                                   "point-" + hashlib.sha256(point.encode()).hexdigest())
                    try:
                        if fact_id not in project["facts"] and not using_sample:
                            raw, version = read_inventory()
                            saved = next((p for p in raw["projects"] if p["id"] == project_id), None)
                            if saved is None or project_evidence(saved) != project["facts"]:
                                raise ValueError("The saved project changed. Generate a new draft and try again.")
                            saved["facts"][fact_id] = point
                            save_inventory(raw, version)
                        elif using_sample:
                            st.session_state.setdefault("sample_extra_facts", {}).setdefault(project_id, {})[fact_id] = point
                    except (OSError, ValueError) as exc:
                        st.error(str(exc))
                    else:
                        project["facts"][fact_id] = point
                        st.session_state["draft_inventory"] = inventory
                        bullets[slot:slot+1] = [{"text": point, "fact_ids": [fact_id]}]
                        st.session_state["bullet_replacement"] = (f"bullet-{revision}-{project_id}-{slot+1}", point)
                        st.rerun()
        if len(bullets) == 3 and st.button("Use first two bullets", key=f"trim-{revision}-{project_id}"):
            bullets.pop()
            st.rerun()
        for index, bullet in enumerate(selection["bullets"], start=1):
            widget_key = f"bullet-{revision}-{project_id}-{index}"
            if widget_key not in st.session_state:
                st.session_state[widget_key] = bullet["text"]
            bullet["text"] = st.text_area(f"Bullet {index}", max_chars=MAX_BULLET_LENGTH,
                                         key=widget_key, height=80)
            if st.button("Redraft this bullet", key=f"rewrite-{widget_key}"):
                try:
                    with st.spinner("Rewriting this bullet with local Ollama…"):
                        revised = redraft_bullet(st.session_state["active_job"], project, bullet, inventory)
                except (ValueError, OSError, http.client.HTTPException) as exc:
                    st.error(f"Could not redraft this bullet. {exc}")
                else:
                    bullet["text"] = revised
                    st.session_state["bullet_replacement"] = (widget_key, revised)
                    st.rerun()
            supporting_facts = [project["facts"].get(fact_id, "Missing fact") for fact_id in bullet["fact_ids"]]
            st.text("Supporting facts\n" + "\n".join(supporting_facts))
            for fact_id in bullet["fact_ids"]:
                if source_url := project.get("fact_sources", {}).get(fact_id):
                    st.link_button("View project source", source_url, key=f"source-{widget_key}-{fact_id}")

for group, limit in SKILL_LIMITS.items():
    available = list(dict.fromkeys(inventory["skills"].get(group, [])))
    current = [value for value in draft["skills"][group] if value in available]
    draft["skills"][group] = st.multiselect(group, available, default=current, max_selections=limit,
                                            key=f"skills-{revision}-{group}")

with st.expander("Job match review"):
    st.caption("Matches use the posting’s wording, common technology aliases, and your saved evidence. Check experience levels and compound requirements against the full posting.")
    st.dataframe(match_review(st.session_state["active_job"], profile, inventory, draft), hide_index=True)

try:
    source = render_source(profile, inventory, draft)
except (KeyError, OSError, TypeError, ValueError) as exc:
    st.error(f"Fix the draft before exporting. {exc}")
    st.stop()

st.subheader("Export")
file_stem = "sample-resume" if using_sample else "resume"
if st.button("Build PDF", type="primary"):
    st.session_state.pop("pdf", None)
    try:
        with st.spinner("Compiling with pdfLaTeX…"):
            st.session_state["pdf"] = (source, compile_pdf(source, require_one_page=False))
    except (RuntimeError, ValueError) as exc:
        st.error(str(exc))

stored = st.session_state.get("pdf")
if stored and stored[0] == source:
    st.pdf(stored[1], height=720)
    pages = len(PdfReader(io.BytesIO(stored[1])).pages)
    if pages != 1:
        st.warning(f"The draft spans {pages} pages. Shorten it and build again to export a one-page resume.")
    else:
        st.download_button("Download PDF", stored[1], f"{file_stem}.pdf", "application/pdf", on_click="ignore")
        with st.form(f"archive-{revision}"):
            company = st.text_input("Company (optional)")
            role = st.text_input("Role (optional)")
            archive = st.form_submit_button("Save application")
        if archive:
            try:
                created = save_application(company, role, st.session_state["active_job"], stored[1])
            except sqlite3.Error as exc:
                st.error(f"Could not save the application. {exc}")
            else:
                st.success("Saved to Application History." if created else "This version is already in Application History.")
st.download_button("Download LaTeX", source, f"{file_stem}.tex", "application/x-tex", on_click="ignore")
