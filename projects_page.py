"""Streamlit page for managing the personal project and skill inventory."""

import json
from urllib.parse import urlsplit

import streamlit as st

from github_import import MAX_SUMMARY_LENGTH, draft_from_github, github_repo_url, github_username, list_public_repositories
from inventory import read_inventory, save_inventory, split_choices, update_project
from render import link as validate_link
from tailor import DATA, MAX_BULLET_LENGTH, SKILL_LIMITS


def _profile_github_username():
    try:
        profile = json.loads((DATA / "profile.json").read_text(encoding="utf-8-sig"))
        for link in profile.get("links", []):
            if urlsplit(link.get("url", "")).netloc.lower() in {"github.com", "www.github.com"}:
                return github_username(link["url"])
    except (OSError, ValueError):
        pass
    return ""


def _github_repos_in_inventory(projects):
    saved = {}
    for project in projects:
        try:
            url = github_repo_url(project.get("link", {}).get("url", ""))
        except ValueError:
            continue
        saved[url.casefold()] = project
    return saved


@st.cache_data(ttl=300, show_spinner=False)
def _load_repos(owner, page):
    try:
        repos, has_next = list_public_repositories(owner, page)
        return repos, has_next, ""
    except (KeyError, TypeError, ValueError) as exc:
        return [], False, str(exc)


def _prepare_repo(link, saved):
    try:
        url = github_repo_url(link)
        if existing := saved.get(url.casefold()):
            raise ValueError(f"{existing['title']} is already saved. Choose it from the project list to edit it.")
        with st.spinner("Preparing your project review from GitHub…"):
            draft, note = draft_from_github(url)
    except (OSError, ValueError) as exc:
        return str(exc)
    st.session_state["repo_seed"] = draft
    st.session_state["repo_note"] = note
    st.session_state["repo_revision"] = st.session_state.get("repo_revision", 0) + 1
    return ""


def _github_picker(saved):
    owner = st.session_state.get("github_owner") or _profile_github_username()
    with st.expander("Change GitHub profile" if owner else "Find your GitHub repositories", expanded=not owner):
        with st.form("github_profile"):
            account = st.text_input("GitHub username or profile URL", value=owner)
            submitted = st.form_submit_button("Show repositories")
        if submitted:
            try:
                st.session_state["github_owner"] = github_username(account)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.session_state["github_page"] = 1
                st.rerun()

    if not owner:
        return

    page = st.session_state.get("github_page", 1)
    with st.spinner("Loading GitHub repositories…"):
        repos, has_next, error = _load_repos(owner, page)
    if error:
        st.warning(error)
    elif not repos:
        st.info(f"No public repositories found for @{owner} on this page.")
    else:
        by_url = {repo["url"]: repo for repo in repos}

        def repo_label(url):
            repo = by_url[url]
            flags = [label for active, label in ((url.casefold() in saved, "Saved"), (repo["fork"], "Fork"), (repo["archived"], "Archived")) if active]
            return " · ".join([repo["name"], *flags])

        count = f"{len(repos)} on this page" if page > 1 or has_next else str(len(repos))
        selected = st.selectbox(f"Public repositories for @{owner} ({count})", list(by_url), index=None,
                                format_func=repo_label, placeholder="Search or select a repository",
                                key=f"github-pick-{owner.lower()}-{page}")
        if selected:
            if by_url[selected]["description"]:
                st.text(by_url[selected]["description"])
            if existing := saved.get(selected.casefold()):
                st.info(f"{existing['title']} is already saved. Choose it from the project list to edit it.")
            else:
                if st.session_state.get("repo_attempt_url") != selected:
                    st.session_state["repo_attempt_url"] = selected
                    st.session_state["repo_attempt_error"] = _prepare_repo(selected, saved)
                if err := st.session_state.get("repo_attempt_error"):
                    st.error(err)
                    if st.button("Retry project draft"):
                        st.session_state["repo_attempt_error"] = _prepare_repo(selected, saved)
                        st.rerun()
        else:
            st.session_state.pop("repo_attempt_url", None)

    previous, following, refresh = st.columns(3)
    if page > 1 and previous.button("Previous repositories"):
        st.session_state["github_page"] = page - 1
        st.rerun()
    if has_next and following.button("Next repositories"):
        st.session_state["github_page"] = page + 1
        st.rerun()
    if refresh.button("Refresh repositories"):
        _load_repos.clear(owner, page)
        st.rerun()

st.title("Projects & Skills")

try:
    inventory, version = read_inventory()
except (OSError, ValueError) as exc:
    st.error(f"Could not open your inventory. {exc}")
    st.stop()

if note := st.session_state.pop("inventory_notice", None):
    st.success(note)

by_id = {project["id"]: project for project in inventory["projects"]}
saved_repos = _github_repos_in_inventory(inventory["projects"])
st.subheader("Projects")
chosen = st.selectbox(f"Saved résumé projects ({len(by_id)})", [None, *by_id],
                      format_func=lambda item: by_id[item]["title"] if item else "Add a new project",
                      help="Choose Add a new project to browse GitHub or enter a project manually.",
                      key="saved-project-picker")
project = by_id.get(chosen, {})

if chosen is None:
    st.subheader("Add from GitHub")
    _github_picker(saved_repos)
    with st.expander("Use a repository link instead"):
        with st.form("github_import"):
            repo_link = st.text_input("Public GitHub repository URL", placeholder="https://github.com/your-name/your-project")
            draft_requested = st.form_submit_button("Draft from GitHub")
        if draft_requested and (error := _prepare_repo(repo_link, saved_repos)):
            st.error(error)

    if seed := st.session_state.get("repo_seed"):
        project = seed
        st.subheader(f"Review {seed['title']}")
        st.info(st.session_state["repo_note"])
        st.caption("Review the draft and edit the bullets to reflect what you personally did before saving.")
        suggestions = ([seed["summary"]] if seed.get("summary") else []) + seed["bullets"]
        if suggestions:
            with st.expander("Read the GitHub excerpts behind the draft"):
                for suggestion in suggestions:
                    st.text(suggestion["text"])
                    for fact_id in suggestion["fact_ids"]:
                        st.text(seed["evidence"][fact_id])

saved_link = project.get("link", {})
bullet_values = list(project.get("facts", {}).values())
if not bullet_values:
    bullet_values = [bullet["text"] for bullet in project.get("bullets", [])]
form_revision = st.session_state.get("repo_revision", 0) if chosen is None else 0

with st.form(f"project_editor-{chosen}-{version}-{form_revision}"):
    title = st.text_input("Project name", value=project.get("title", ""), max_chars=100)
    subtitle = st.text_input("Project summary", value=project.get("subtitle", ""), max_chars=MAX_SUMMARY_LENGTH)
    date = st.text_input("Date", value=project.get("date", ""), max_chars=40,
                         help="For GitHub drafts, this starts with the repository’s creation month. Edit it to match your project dates.")
    technologies = st.text_input("Technologies used", value=", ".join(project.get("technologies", [])), help="Separate entries with commas.")
    keywords = st.text_input("Search keywords", value=", ".join(project.get("keywords", [])), help="Optional terms that help match jobs to this project.")
    project_url = st.text_input("Project link", value=saved_link.get("url", ""))
    bullet_lines = st.text_area("Resume bullets", value="\n".join(bullet_values), height=165,
                               help=f"One verified contribution per line, up to {MAX_BULLET_LENGTH} characters per line.")
    contributions = st.text_area("What I personally contributed", "\n".join(project.get("contributions", [])),
                                 help="One verified fact per line. These notes can be cited in future drafts.")
    results = st.text_area("Verified project results", "\n".join(project.get("results", [])),
                           help="Add measured results with their units and context, one per line.")
    project_submitted = st.form_submit_button("Save project", type="primary")

if project_submitted:
    try:
        project_url = project_url.strip()
        link = None
        if project_url:
            if project_url == saved_link.get("url"):
                link = saved_link
            elif urlsplit(project_url).netloc.lower() in {"github.com", "www.github.com"}:
                link = {"label": "GitHub", "url": github_repo_url(project_url), "icon": "github"}
            else:
                link = {"label": "Project link", "url": project_url, "icon": "website"}
            validate_link(link)
            if link["icon"] == "github":
                duplicate = saved_repos.get(github_repo_url(link["url"]).casefold())
                if duplicate and duplicate["id"] != chosen:
                    raise ValueError(f"This GitHub repository is already saved as {duplicate['title']}.")
        saved = update_project(inventory, chosen, title=title, subtitle=subtitle, date=date, technologies=technologies,
                               keywords=keywords, bullet_lines=bullet_lines, link=link, contributions=contributions, results=results)
        save_inventory(inventory, version)
    except (OSError, ValueError) as exc:
        st.error(str(exc))
    else:
        st.session_state.pop("repo_seed", None)
        st.session_state.pop("repo_note", None)
        st.session_state["inventory_notice"] = f"Saved {saved['title']}."
        st.rerun()

st.subheader("Skills")
with st.form(f"skills_editor-{version}"):
    updated = {
        group: split_choices(st.text_area(group, "\n".join(inventory["skills"].get(group, [])), height=130,
                                          help="Enter one skill per line."))
        for group in SKILL_LIMITS
    }
    skills_submitted = st.form_submit_button("Save skills")

if skills_submitted:
    try:
        inventory["skills"].update(updated)
        save_inventory(inventory, version)
    except (OSError, ValueError) as exc:
        st.error(str(exc))
    else:
        st.session_state["inventory_notice"] = "Saved skills."
        st.rerun()
