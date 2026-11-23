"""Read and atomically update the local project and skill inventory."""

import hashlib
import json
import re

from json_store import save_json
from tailor import DATA, MAX_BULLET_LENGTH, SKILL_LIMITS, validate_inventory

INVENTORY = DATA / "projects.json"


def read_inventory(path=INVENTORY):
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {"projects": [], "skills": {group: [] for group in SKILL_LIMITS}}, None
    inventory = json.loads(raw.decode("utf-8-sig"))
    return validate_inventory(inventory, allow_empty=True), hashlib.sha256(raw).hexdigest()


def save_inventory(inventory, version, path=INVENTORY):
    validate_inventory(inventory, allow_empty=True)
    save_json(path, inventory, version)


def split_choices(text):
    choices = {}
    for value in re.split(r"[\n,]", text):
        if value := value.strip():
            choices.setdefault(value.casefold(), value)
    return list(choices.values())


def update_project(inventory, project_id, *, title, subtitle, date, technologies, keywords, bullet_lines, link,
                   contributions=None, results=None):
    title = title.strip()
    if not title:
        raise ValueError("Enter a project name.")
    texts = list(dict.fromkeys(line.strip() for line in bullet_lines.splitlines() if line.strip()))
    if any(len(line) > MAX_BULLET_LENGTH for line in texts):
        raise ValueError(f"Keep each bullet within {MAX_BULLET_LENGTH} characters.")
    projects = inventory["projects"]
    by_id = {project["id"]: project for project in projects}
    original = by_id.get(project_id, {})
    if project_id and not original:
        raise ValueError("This project is no longer in the inventory.")
    if not project_id:
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "project"
        project_id = slug
        suffix = 2
        while project_id in by_id:
            project_id = f"{slug}-{suffix}"
            suffix += 1

    previous_facts = original.get("facts", {})
    previous_ids = {text: fact_id for fact_id, text in previous_facts.items()}
    facts = {}
    next_id = 1
    for text in texts:
        fact_id = previous_ids.get(text)
        if not fact_id:
            while f"fact-{next_id}" in previous_facts or f"fact-{next_id}" in facts:
                next_id += 1
            fact_id = f"fact-{next_id}"
        facts[fact_id] = text

    project = {
        **original, "id": project_id, "title": title, "subtitle": subtitle.strip(), "date": date.strip(),
        "technologies": split_choices(technologies), "keywords": split_choices(keywords), "facts": facts,
    }
    for name, lines in (("contributions", contributions), ("results", results)):
        if lines is not None:
            project[name] = list(dict.fromkeys(line.strip() for line in lines.splitlines() if line.strip()))
    validate_inventory({"projects": [project], "skills": {}})
    if link:
        project["link"] = link
    else:
        project.pop("link", None)
    if original:
        projects[projects.index(original)] = project
    else:
        projects.append(project)
    return project
