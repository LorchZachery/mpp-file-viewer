---
name: mpp-file-viewer
description: "Microsoft Project .mpp file viewer and converter that runs tested scripts on the real file instead of guessing. Use when someone has an .mpp file (a project plan or schedule from Microsoft Project) and asks to open, view, read, convert or edit it without Microsoft Project, on a Mac, Chromebook, Windows or Linux, or now that Project Online is gone. Converts MPP to Excel (XLSX), MPP to PDF as a Gantt chart, MPP to an offline web page with a searchable task list and Gantt chart, and MPP to CSV, Markdown, JSON or Project XML that ProjectLibre and other planners import. Answers questions from the plan: which tasks are late, who does what, what is on the critical path, what is due this month, milestones, costs, baselines, holidays and task links. Reads files from Project 2000 to Project 2024 and Microsoft 365, single files, folders or zips, and explains damaged, password-protected or unsupported files in plain words."
license: MIT
compatibility: Python 3.9+ standard library. Works offline; no Microsoft Project, no account, no upload. PDFs of plans in non-Western alphabets need Chrome, Edge, Chromium or Brave installed.
metadata:
  author: Lorch Labs LLC
  version: "1.0.0"
---

# MPP File Viewer

Open, question and convert Microsoft Project `.mpp` files with deterministic scripts. An .mpp is a binary OLE file: **never try to read one in the chat, guess its contents, or retype a schedule by hand**. Run the scripts, then report what they printed.

## Ground rules (always)

- **Inspect first.** Run `info.py` on the input. It gives the dates, progress, task and resource counts, cost, calendars and top-level phases, and lists files it can't read with the reason.
- **Never change the user's files.** The scripts only read them and write into a new output folder (`-o`). `convert.py` refuses to replace earlier results unless `--overwrite`, and even then only replaces files it wrote itself.
- **Dates, durations, costs and percentages come from the file.** They are what Project last calculated and saved. The scripts don't reschedule anything, so don't present your own arithmetic as the plan's dates.
- **"Late" compares with a date.** `--late` lists unfinished tasks whose finish date is before today, or before `--as-of DATE`. Say which date was used. If the user asks about an old plan, mention when it was last saved.
- **Report every count and note** the scripts print: files converted and failed, tasks, resources, warnings. Never summarize a note away.
- **It can't write .mpp.** For editing, give Project XML (`--to xml`), Microsoft Project's own exchange format (not yet tested in Microsoft Project itself), or the Excel file. Say so before the user relies on it.

## Running the scripts

Scripts are in `scripts/` next to this file and need only Python 3.9+. Paths are relative to this skill's folder, for example `python3 scripts/info.py ~/Downloads/plan.mpp`. All scripts have `--help`, print Markdown by default and JSON with `--json`. Exit code 0 means every file worked, 3 means some did and some didn't, 1 means none did or the input was wrong (the message says why), 2 is a mistyped option.

Inputs: `.mpp` files, `.mpt` templates, folders (subfolders included; `--no-recursive` for the top level only) and `.zip` files of them, mixed freely.

## Which command for which request

| The user says | Run |
|---|---|
| "I have a project file somewhere", no path given | `info.py` with no file (or `find_files.py FOLDER`): it lists the plans it finds, newest first; ask which one |
| "What's in this .mpp?", "summarize this project plan" | `info.py FILE` |
| "Show me the schedule", "list the tasks" | `info.py FILE --tasks` |
| "What's late?", "what's overdue?" | `info.py FILE --late` (add `--as-of 2026-03-31` for another date) |
| "What is Ann working on in March?" | `info.py FILE --who "Ann" --from 2026-03-01 --to 2026-03-31` |
| "What's the critical path?", "the milestones?" | `info.py FILE --critical`, `info.py FILE --milestones` |
| "When does the testing start?", "find the permit tasks" | `info.py FILE --find "testing"` |
| "Tell me everything about task 24" | `info.py FILE --id 24` |
| "Who's on this project?", "what does each person cost?" | `info.py FILE --resources` |
| "Open this .mpp without Project", "I'm on a Mac" | `convert.py FILE -o converted` (web page, Excel and PDF), then point to the files |
| "MPP to Excel", "for Google Sheets" | `convert.py FILE -o converted --to xlsx` |
| "MPP to PDF", "print the Gantt chart" | `convert.py FILE -o converted --to pdf` (`--paper a4`, `a3`, `letter` or `tabloid`) |
| "Open it in ProjectLibre / Smartsheet / another planner", "convert to XML" | `convert.py FILE -o converted --to xml` |
| "Convert all my project files" | `convert.py FOLDER -o converted` and show `conversion-report.csv` |
| "CSV" / "Markdown" / "JSON" / "everything" | `--to csv` / `--to md` / `--to json` / `--to all` |

Filters combine. A question about the plan is answered with `info.py`; only convert when the user wants a file.

## Workflow

1. **Inspect**: `python3 scripts/info.py INPUT`. If the user hasn't found or received the file yet, use `references/getting-mpp-files.md`.
2. **Ask only what changes the result**: which formats (default is web page, Excel and PDF) and the paper size if they plan to print. If they only asked a question, answer it from `info.py`.
3. **Run** `convert.py`.
4. **Report** in this shape:

```markdown
**Done:** <what was made, where>

| | |
|---|---|
| Files converted | ... |
| Tasks | ... |
| Dates | ... to ... |
| Progress | ...% |

- <each file or folder made, one line each>
- <each note, in plain words>

Open: `<path to the .html or .pdf>`
Next: <one line, e.g. open the .xlsx in Excel to sort and filter>
```

5. Tell the user how to open what was made: double-click the `.html` (any browser, offline; search, filter, collapse phases, click a task for its details), open the `.xlsx` in Excel, Google Sheets or Numbers, print or send the `.pdf`.

Can't do: write or edit .mpp files, open files with a password to open, read Project 98 and older files, or fetch plans that only live online (Project for the web, Planner, Project Online). Say so plainly and give the workaround from `references/troubleshooting.md`.

No code execution available? Explain what the scripts would do and point the user to the repository; don't try to parse an .mpp in the chat.

## References

- `references/getting-mpp-files.md`: where .mpp files come from, finding old ones, what Project Online's end means, and which command answers common requests.
- `references/outputs.md`: what each output holds, every column, how dates, durations and links are written, and how to import the XML elsewhere.
- `references/troubleshooting.md`: files that won't open, passwords, linked sub-projects, missing columns, odd dates, and what each note means.
