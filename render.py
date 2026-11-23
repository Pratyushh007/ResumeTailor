"""Build the resume from plain-text data and compile it using local pdfLaTeX."""

import argparse
import io
import os
import re
import shutil
import subprocess
import tempfile
from itertools import zip_longest
from pathlib import Path
from urllib.parse import quote, urlsplit

from tailor import ROOT, generate, load_data, validate_draft

TEMPLATE = ROOT / "template" / "resume.tex"
ESCAPES = str.maketrans({
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "#": r"\#", "$": r"\$",
    "%": r"\%", "&": r"\&", "_": r"\_", "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}", "–": "--", "—": "---", "’": "'", "“": "``", "”": "''",
    "\u00a0": " ", "\u2011": "-", "\u200b": "", "\ufeff": "",
})
ICON = {"github": r"\faGithub\ ", "linkedin": r"\faLinkedin\ ", "website": r"\faGlobe\ ", "email": r"\faEnvelope\ "}


def escape(value):
    return " ".join(value.split()).translate(ESCAPES)


def link(value):
    if not value:
        return ""
    label = ICON.get(value.get("icon"), "") + escape(value["label"])
    url = value["url"]
    parsed = urlsplit(url)
    if any(character.isspace() or ord(character) < 32 for character in url) or not (
        (parsed.scheme in {"https", "http"} and parsed.hostname and not parsed.username)
        or (parsed.scheme == "mailto" and "@" in parsed.path and not parsed.netloc)
    ):
        raise ValueError("Resume links must use HTTPS, HTTP, or mailto.")
    destination = quote(url, safe=":/?@!$&'()*+,-.;=_#[]%~")
    destination = destination.translate(str.maketrans({"#": r"\#", "%": r"\%", "&": r"\&"}))
    return rf"\href{{{destination}}}{{{label}}}"


def section(title, rows, options=""):
    if not rows:
        return ""
    return "\n".join((rf"\section{{\textbf{{{title} :}}}}", rf"\begin{{itemize}}{options}", *rows, r"\end{itemize}"))


def entry(title, subtitle, date, right="", bullets=()):
    header = rf"\resumeEntry{{{escape(title)}}}{{{subtitle}}}{{{escape(date)}}}{{{right}}}"
    if not bullets:
        return header
    return "\n".join((header, r"\begin{itemize}\small", *(rf"\item {escape(bullet)}" for bullet in bullets), r"\end{itemize}"))


def detail(label, text, date):
    return rf"\resumeDetail{{{escape(label)}}}{{{text}}}{{{escape(date)}}}"


def _profile_header(profile):
    left = [rf"\textbf{{\Large {escape(profile['name'])}}}"]
    left.extend(map(escape, profile.get("headline", [])))
    right = []
    if profile.get("phone"):
        right.append(r"\faPhone\ " + escape(profile["phone"]))
    right.extend(link({"url": f"mailto:{email}", "label": email, "icon": "email"}) for email in profile.get("emails", []))
    if profile.get("links"):
        right.append(r"\quad ".join(map(link, profile["links"])))
    rows = [f"{a} & {b}" for a, b in zip_longest(left, right, fillvalue="")]
    return (r" \\" + "\n").join(rows)


def render_source(profile, inventory, draft):
    validate_draft(draft, inventory)
    by_id = {project["id"]: project for project in inventory["projects"]}
    project_rows = []
    for selection in draft["projects"]:
        project = by_id[selection["project_id"]]
        subtitle = escape(project.get("subtitle", ""))
        technologies = escape(", ".join(project["technologies"]))
        if technologies:
            prefix = r" \textbar{} " if subtitle else ""
            subtitle += rf"\textbf{{{prefix}{technologies}}}"
        project_rows.append(entry(project["title"], subtitle, project.get("date", ""), link(project.get("link")),
                                  [bullet["text"] for bullet in selection["bullets"]]))
    skills = {**draft["skills"], "Coursework": profile.get("coursework", [])}
    replacements = {
        "HEADER": _profile_header(profile),
        "EDUCATION": section("Education", [
            entry(item["school"], escape(item["degree"]), item.get("date", ""), escape(item.get("location", "")))
            for item in profile.get("education", [])
        ]),
        "PROJECTS": section("Projects", project_rows),
        "EXPERIENCE": section("Experience", [
            entry(item["role"], escape(item["organization"]), item.get("date", ""), bullets=item.get("bullets", []))
            for item in profile.get("experience", [])
        ]),
        "SKILLS": section("Technical Skills and Interests", [
            rf"\item \textbf{{{escape(group)}:}} {escape(', '.join(values))}."
            for group, values in skills.items() if values
        ], "[itemsep=4pt]"),
        "PROBLEM_SOLVING": section("Problem Solving", [
            detail(item["name"] + " :", link(item["link"]), "") for item in profile.get("problem_solving", [])
        ]),
        "CERTIFICATIONS": section("Certifications", [
            detail(item["name"], "-- " + escape(item["issuer"]), item.get("date", ""))
            for item in profile.get("certifications", [])
        ], "[itemsep=5pt]"),
    }
    template = TEMPLATE.read_text(encoding="utf-8")
    marker = r"^%% ([A-Z_]+) %%$"
    markers = re.findall(marker, template, re.MULTILINE)
    if sorted(markers) != sorted(replacements):
        raise ValueError("Keep each resume section marker in template/resume.tex exactly once.")
    return re.sub(marker, lambda match: replacements[match[1]], template, flags=re.MULTILINE)


def _find_compiler():
    if configured := os.getenv("RESUME_PDFLATEX"):
        if Path(configured).is_file():
            return str(Path(configured).resolve())
        raise RuntimeError("RESUME_PDFLATEX must point to an existing pdflatex executable.")
    if compiler := shutil.which("pdflatex"):
        return compiler
    portable = ROOT / ".venv" / "miktex" / "texmfs" / "install" / "miktex" / "bin" / "x64" / "pdflatex.exe"
    if portable.is_file():
        return str(portable)
    for var, subdir in (("LOCALAPPDATA", "Programs"), ("ProgramFiles", "")):
        if location := os.getenv(var):
            for directory in ("MiKTeX", "MiKTeX 2.9"):
                candidate = Path(location, subdir, directory, "miktex", "bin", "x64", "pdflatex.exe")
                if candidate.is_file():
                    return str(candidate)
    raise RuntimeError("MiKTeX was not found. Install it or set RESUME_PDFLATEX to pdflatex.exe.")


def compile_pdf(source, *, require_one_page=True):
    compiler = _find_compiler()
    from pypdf import PdfReader

    with tempfile.TemporaryDirectory(prefix="resume-") as directory:
        workspace = Path(directory)
        (workspace / "resume.tex").write_text(source, encoding="utf-8")
        try:
            completed = subprocess.run(
                [compiler, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", "-no-shell-escape", "resume.tex"],
                cwd=workspace, capture_output=True, encoding="utf-8", errors="replace", timeout=120,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("MiKTeX timed out. Check for a package installation prompt and try again.") from exc
        except OSError as exc:
            raise RuntimeError(f"Could not start pdfLaTeX. {exc}") from exc
        output = workspace / "resume.pdf"
        if completed.returncode or not output.is_file():
            last_lines = "\n".join((completed.stdout + completed.stderr).strip().splitlines()[-24:])
            raise RuntimeError(f"LaTeX could not compile the resume.\n{last_lines}")
        pdf = output.read_bytes()
    pages = len(PdfReader(io.BytesIO(pdf)).pages)
    if require_one_page and pages != 1:
        raise ValueError(f"The resume uses {pages} pages. Shorten the project bullets or adjust the template to fit one page.")
    return pdf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--sample", action="store_true", help="use example data and the built-in sample job")
    inputs.add_argument("--job", type=Path, help="read a job description from a UTF-8 text file")
    parser.add_argument("--keyword", action="store_true", help="rank projects and use existing bullets")
    parser.add_argument("--tex-only", action="store_true", help="save editable TeX without compiling")
    args = parser.parse_args()
    try:
        profile, inventory, using_sample = load_data(sample=args.sample)
        if using_sample and not args.sample:
            raise ValueError("Add your profile and projects in data/ before tailoring to a job, or use --sample.")
        job = "Software developer for Android development with Kotlin and a JavaScript web application" if args.sample else args.job.read_text(encoding="utf-8-sig")
        draft, note = generate(job, inventory, use_ollama=not (args.sample or args.keyword))
        source = render_source(profile, inventory, draft)
        directory = ROOT / "output"
        if not args.tex_only:
            directory /= "pdf"
        output = directory / ("sample-resume" if args.sample else "resume")
        output.parent.mkdir(parents=True, exist_ok=True)
        if args.tex_only:
            output = output.with_suffix(".tex")
            output.write_text(source, encoding="utf-8")
        else:
            output = output.with_suffix(".pdf")
            output.write_bytes(compile_pdf(source))
        print(note)
        print(output)
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
