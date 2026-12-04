# Resume Tailor

Paste a job description, review the selected projects and skills, and export a one-page PDF in the supplied LaTeX format. The app runs on your computer. It uses Ollama over localhost and falls back to keyword ranking and saved bullets whenever Ollama is unavailable or produces an invalid draft.

## Deploy on Streamlit Community Cloud

1. Sign in to [Streamlit Community Cloud](https://share.streamlit.io/) with the GitHub account that can access this repository. Choose **Create app** and **Yup, I have an app**.
2. Select repository `Pratyushh007/ResumeTailor`, branch `main`, and entrypoint `app.py`. Choose an available app URL and click **Deploy**. Community Cloud installs Python dependencies from `requirements.txt` and the Linux PDF compiler and fonts from `packages.txt`.
3. For personal use, set app visibility to private in the sharing settings before entering real résumé data. All viewers of this single-user app share the same saved records.
4. Test with the included fictional profile. Turn off **Rewrite bullets with local Ollama**, paste a job description, then choose **Generate draft** and **Build PDF**. The desktop Ollama service only runs on your computer. The hosted version supports keyword drafting, manual review and PDF export without an AI API key.
5. Download the PDFs you want to keep. Community Cloud can discard local files, including saved projects and application history. [Deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) · [Storage guidance](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data)

## Windows setup

On this computer, double-click **Resume Tailor** on the desktop or **Launch Resume Tailor.cmd** in the project folder. The launcher checks the two local services, starts them when needed, and opens the app.

From PowerShell in this folder, create the environment and install the Python dependencies. If `.venv` already exists, you can use it.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

1. The app detects the project’s portable MiKTeX in `.venv/miktex` if available. On another machine, install [MiKTeX](https://miktex.org/howto/install-miktex) and allow missing packages to install on the first compile. Open a new PowerShell session if the installer changes your `PATH`. You can also set `$env:RESUME_PDFLATEX` to the full path to `pdflatex.exe`.
2. Install [Ollama for Windows](https://ollama.com/download/windows) for AI-written bullets. Use the default local endpoint, `127.0.0.1:11434`, and download the model once with `ollama pull qwen2.5:3b`. Set Ollama to [local-only mode](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) using `OLLAMA_NO_CLOUD=1` in the server environment. `$env:RESUME_OLLAMA_MODEL` can select a different installed local model. The keyword workflow works without Ollama.
3. Run the sample export to check MiKTeX and its packages. The PDF goes to `output/pdf/sample-resume.pdf`.

```powershell
.\.venv\Scripts\python.exe render.py --sample
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

The app listens on [localhost:8501](http://127.0.0.1:8501). During first-time setup, downloads are required for dependencies, LaTeX packages, and the model. Generating resumes after setup uses local tools and files.

On this Windows machine, the portable Ollama runtime and Qwen model are under `%LOCALAPPDATA%\ResumeTailor`. If the local AI server has stopped, run `.\start-ollama.ps1` from the project folder in a separate PowerShell terminal. The script serves Ollama on localhost with its cloud features disabled. If Ollama is already running, open the app directly.

## Resume data and template

- `data/profile.json` contains fixed information such as contact links, education, experience, coursework, problem solving, and certifications.
- `data/projects.json` contains projects, their actual technologies, approved skill lists, and saved project facts. Give every project a unique ID and every project fact a unique key within that project. Keep each fact on one line under 221 characters. Each fact can also serve as a bullet in keyword mode.
- `data/*.example.json` are fictional examples. If both personal files are missing, the app shows the sample profile. The personal JSON files and generated `output/` are ignored by Git. Keep them off public repos. A folder inside OneDrive is still subject to your OneDrive sync settings.
- `template/resume.tex` is the editable layout. Keep the `%% SECTION %%` markers in place so Python can insert the content. Drafts use up to three projects and aim for two or three distinct bullets per project when evidence allows. Use **Add a project point** in the draft to enter a fact or review a suggestion from a linked GitHub repository. You can shorten a three-bullet entry to two to fit the one-page PDF.

## Projects & Skills

Open **Saved Résumé Data** to edit your saved project descriptions, internships, skills and profile details. Choose **Import a résumé** to upload a text-based PDF, DOCX or UTF-8 text file, or paste its text. Select **Extract details** to get suggestions from local Ollama. Review each item, choose an existing record or **Add a new entry**, and select **Save to résumé data**. Your next personal résumé build reads the saved changes.

Open **Projects & Skills** in the app sidebar. Pick **Add a project** or select a saved project to edit. Add or edit the skills in the two skill groups and select **Save skills**. Changes go to `data/projects.json` and are available when you generate your next resume.

**Projects & Skills** lists the public repositories for the GitHub profile already in your resume. Use **Change GitHub profile** to browse a different account. Select a repository to prefill the form with a project summary, draft bullets, detected technologies, topics, repository creation month, and link. **Use a repository link instead** also accepts a direct public repo URL.

The app reads the repository description, README, language breakdown, and metadata from GitHub. Local Ollama drafts the summary and bullets, and the review shows the excerpts supporting each suggestion. If Ollama is unavailable, the app uses the repository description and README excerpts. If GitHub has too little detail, add bullets manually. Check the project date and edit the bullets to reflect your contribution before selecting **Save project**. The GitHub connection is read-only and uses public data without credentials. You can add projects manually and tailor your resume offline.

## Tailor a resume

Pin projects before generating to include them in future drafts. During review, use the project selector and move buttons to change the lineup. **Redraft this bullet** asks local Ollama to rewrite just that bullet using its original citations. **Job match review** looks for the posting’s terms in your saved evidence and current resume and flags requirements to review.

Each project can also store personal contributions and verified results. Enter one fact per line on **Projects & Skills**. These facts are available to both drafting modes alongside the repository facts.

**Build PDF** previews the compiled pages. Once it fits on one page, you can download the PDF or save the exact PDF and posting together with optional company and role labels. In **Application History**, select an entry to reopen it or choose **Delete saved application** and confirm to remove its PDF and job description. History and pin preferences are stored locally in `data/applications.sqlite3`.

Paste the job description and select **Generate draft**. Read the supporting facts under each bullet and edit as needed. Review the skills, then select **Build PDF** and **Download PDF**. You can also download the filled LaTeX source. The app checks project IDs, skill choices, citations, and numbers. Reviewing the bullets against the facts is still necessary because these checks cannot establish that every paraphrase is accurate.

For command-line export, save the job description as a UTF-8 text file and run:

```powershell
.\.venv\Scripts\python.exe render.py --job path\to\job.txt
```

Add `--keyword` to use your saved wording or `--tex-only` to export without a LaTeX compiler. Both flags can be used together.
