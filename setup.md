# Setup Guide (Windows + Anaconda + GitHub Desktop + VS Code)

Follow this once. After it works, the whole pipeline is a few `python ...` commands.

This guide assumes the same environment you used for the ontology-alignment project: Anaconda installed at `D:\ProgramData\anaconda3`, GitHub username `ikhan-apu`, GitHub Desktop and VS Code already installed, PowerShell execution policy already set to `RemoteSigned` (you did this last time).

---

## 1 · Create the `icca-kg` conda environment (5 min)

Open **Anaconda Prompt** from the Start Menu (not PowerShell, not VS Code — this avoids any leftover shell issues from last time).

```bat
cd C:\Users\ThinkPad\Documents\GitHub\icca-kg-enrichment

conda env create -f environment.yml
```

You'll see Conda solve the environment and install packages — takes 2–3 minutes. When it finishes:

```bat
conda activate icca-kg
```

Your prompt should now start with `(icca-kg)`. Verify:

```bat
python -c "import requests, rapidfuzz, dotenv; print('OK')"
```

Expected output: `OK`. If you see an `ImportError`, the environment didn't fully install — run `conda env update -f environment.yml --prune`.

---

## 2 · Set up your `.env` file (3 min)

The `.env` file holds your API keys. Python reads it automatically; Git ignores it; you'll never have to type the keys again.

**Step 1.** In File Explorer, navigate to `C:\Users\ThinkPad\Documents\GitHub\icca-kg-enrichment\`.

**Step 2.** Find the file called `.env.example`. **Make a copy** (Ctrl+C, Ctrl+V) → it creates `.env.example - Copy`.

**Step 3.** Rename the copy to **`.env`** (no extension, starts with a dot). Windows may warn "the file might become unusable" — say yes, that's fine.

> Trouble seeing the file? File Explorer hides files with no extension by default. In the View menu, tick **File name extensions** and **Hidden items**.

**Step 4.** Right-click `.env` → **Open with → VS Code**.

**Step 5.** You'll see two lines. Replace the placeholder text after the `=` sign:

```
GITHUB_TOKEN=ghp_yourActualTokenHere1234567890abcdef
GEMINI_API_KEY=AIzaSyYourActualGeminiKeyHere
```

No quotes, no spaces around `=`. Save (Ctrl+S).

**Step 6.** Verify Python picks them up:

```bat
python -c "import os; from dotenv import load_dotenv; load_dotenv(); print('GH:', bool(os.getenv('GITHUB_TOKEN'))); print('GEM:', bool(os.getenv('GEMINI_API_KEY')))"
```

Expected: `GH: True` and `GEM: True`. If you see `False`, your `.env` has a typo (most often: spaces around `=`, or you saved it as `.env.txt`).

---

## 3 · Point VS Code at the icca-kg environment (1 min)

Open VS Code in the project folder:

```bat
code .
```

(If `code` isn't recognised: in VS Code, open the folder via **File → Open Folder**.)

Then:

1. `Ctrl+Shift+P` → type `Python: Select Interpreter`.
2. Pick the entry showing `D:\ProgramData\anaconda3\envs\icca-kg\python.exe`.
3. Open a new terminal in VS Code: `` Ctrl+` ``. The prompt should start with `(icca-kg)`.

If the prompt doesn't activate (no `(icca-kg)` prefix) — same fix as last time:

```powershell
conda init powershell
```

…then restart VS Code. If the prompt still uses the system Python, switch the terminal shell: in the terminal panel, click the **dropdown arrow next to `+`** and pick **Command Prompt**. That's the simplest fallback.

---

## 4 · Smoke test (2 min)

In the VS Code terminal, with `(icca-kg)` active:

```bat
python experiment.py sample
```

Expected output:

```
sampled 30 repos
```

…and a new file `data\repos.json` appears in your project folder.

If you see `RuntimeError: Set the GEMINI_API_KEY environment variable`, your `.env` isn't being read — re-do step 2.

If you see GitHub rate-limit errors, your `GITHUB_TOKEN` is missing, wrong, or doesn't have the `public_repo` scope.

---

## 5 · First commit + push (1 min)

Open GitHub Desktop. You should see all the scaffolding files listed as changes. In the bottom-left:

- Commit message: `Initial scaffolding: env, code, paper draft`
- Click **Commit to main**
- Click **Push origin** at the top.

Verify by refreshing `https://github.com/ikhan-apu/icca-kg-enrichment` in your browser. You should see all the files **except** `.env`, `data/`, and `paper/*.pdf` (those are gitignored — that's correct).

---

## After this works

You're done with setup. From here, the real work is just running the rest of the pipeline:

```bat
python experiment.py fetch      # ~10 min
python experiment.py llm        # ~5–10 min
python experiment.py baseline   # < 1 min
python experiment.py link       # ~30 min
python build_annotation_csv.py
```

Then you start annotating (see `ANNOTATION_GUIDE.md`).

---

## Troubleshooting cheat-sheet

| Symptom | Most likely cause | Fix |
|---|---|---|
| `RuntimeError: Set the GEMINI_API_KEY...` | `.env` missing or saved as `.env.txt` | Show file extensions in Explorer; rename properly |
| `403 Forbidden` from GitHub API | Token missing or wrong scope | Re-check token; needs `public_repo` |
| `dotenv` import error | Wrong env active | `conda activate icca-kg` |
| `(icca-kg)` doesn't appear in VS Code terminal | PowerShell execution policy or conda init | Same fix as last time, or switch to Command Prompt |
| Files don't show in GitHub after commit | `.env` and `data/` are correctly gitignored | This is the desired behaviour |
| Token leaked: accidentally committed `.env` | The `.gitignore` should prevent this | Immediately revoke at github.com/settings/tokens and generate a new one |
