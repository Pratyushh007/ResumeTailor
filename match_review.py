"""Find literal job requirements in inventory evidence and the reviewed resume."""

import re

from tailor import _mentions

# Also look for common requirements that may be absent from the user's inventory.
TECH = """AWS|Azure|GCP|Docker|Kubernetes|Terraform|CI/CD|Git|GitHub|Linux|Jenkins|React|Angular|Vue|Next.js|
Node.js|TypeScript|JavaScript|HTML|CSS|REST|GraphQL|SQL|PostgreSQL|MySQL|MongoDB|Redis|Kafka|Python|Java|
C++|C#|Go|Rust|Swift|Kotlin|Android|iOS|Spring Boot|Django|Flask|FastAPI|PyTorch|TensorFlow|Agile|
unit testing|integration testing|communication|leadership|machine learning|data structures|algorithms""".replace("\n", "").split("|")
EQUIVALENTS = {"JavaScript": ["JS"], "TypeScript": ["TS"], "Node.js": ["NodeJS"], "PostgreSQL": ["Postgres"],
               "AWS": ["Amazon Web Services"], "Kubernetes": ["K8s"], "Go": ["Golang"]}


def _has_term(text, term):
    if term == "Go":
        return bool(re.search(r"\b(?:Go|Golang)\b", text))
    return any(_mentions(text, name) for name in (term, *EQUIVALENTS.get(term, [])))


def _sources(profile, inventory, draft):
    common = [("Profile", text) for text in profile.get("headline", [])]
    for item in profile.get("experience", []):
        common.extend((item["role"], text) for text in (item["role"], item["organization"], *item.get("bullets", [])))
    common.extend(("Education", f"{item['degree']} at {item['school']}") for item in profile.get("education", []))
    common.extend(("Coursework", text) for text in profile.get("coursework", []))
    common.extend(("Certifications", f"{item['name']} from {item['issuer']}") for item in profile.get("certifications", []))
    common.extend(("Problem Solving", item["name"]) for item in profile.get("problem_solving", []))
    saved, shown = common.copy(), common.copy()
    for group, terms in inventory["skills"].items():
        saved.extend((group, term) for term in terms)
    for group, terms in draft["skills"].items():
        shown.extend((group, term) for term in terms)
    selected = {p["project_id"]: p for p in draft["projects"]}
    for project in inventory["projects"]:
        title = project["title"]
        header = (f"{title} · project heading", " ".join((title, project.get("subtitle", ""), *project["technologies"])))
        saved.extend([(title, fact) for fact in project["facts"].values()] + [header])
        if project["id"] in selected:
            shown.append(header)
            shown.extend((f"{title} · bullet {n}", bullet["text"]) for n, bullet in enumerate(selected[project["id"]]["bullets"], 1))
    return saved, shown


def match_review(job, profile, inventory, draft):
    saved, shown = _sources(profile, inventory, draft)
    terms = list(TECH)
    for group in inventory["skills"].values():
        terms.extend(group)
    for project in inventory["projects"]:
        terms.extend(project["technologies"])
    terms_by_name = {}
    for term in terms:
        terms_by_name.setdefault(term.casefold(), term)
    terms = list(terms_by_name.values())
    rows = []
    seen = set()

    def add(requirement, clause, whole=False):
        if requirement.casefold() in seen:
            return
        seen.add(requirement.casefold())
        evidence = next(((loc, text) for loc, text in saved if _has_term(text, requirement)), None)
        locations = list(dict.fromkeys(loc for loc, text in shown if _has_term(text, requirement)))
        if evidence and locations:
            status = "In resume"
        elif evidence:
            status = "Inventory only"
        elif locations:
            status = "Check draft evidence"
        else:
            status = "Review wording" if whole else "No saved match"
        rows.append({"Requirement": requirement, "Status": status,
                     "Saved evidence": " — ".join(evidence) if evidence else "",
                     "Resume location": ", ".join(locations), "Posting text": clause})

    for line in re.split(r"\n+|;|(?<=[.!?])\s+", job):
        clause = line.strip(" \t•*-")
        if not clause:
            continue
        found = [term for term in terms if _has_term(clause, term)]
        for term in found:
            add(term, clause)
        # Preserve qualifications and unknown terms in mixed requirements for human review.
        remainder = clause
        for term in sorted(found, key=len, reverse=True):
            for name in (term, *EQUIVALENTS.get(term, [])):
                remainder = re.sub(re.escape(name), " ", remainder, flags=re.I)
        words = re.findall(r"\w+", remainder.lower())
        filler = {"and", "or", "with", "in", "of", "using", "required", "preferred", "knowledge", "skills", "experience", "proficiency"}
        if (not found or set(words) - filler) and not clause.endswith(":"):
            add(clause, clause, whole=True)
    return rows
