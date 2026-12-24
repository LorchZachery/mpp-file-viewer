# MPP File Viewer: Open Microsoft Project Files Without Project, Convert MPP to Excel and PDF

An open-source **AI agent skill** that opens, reads and converts Microsoft Project `.mpp` files. Give your AI assistant a project plan and ask in plain words: open this .mpp on my Mac, what's late, who is working on what in March, turn it into Excel, make a PDF of the Gantt chart.

An .mpp only opens in Microsoft Project, which is a paid Windows program, and Microsoft retired Project Online on September 30, 2026. It's a binary file a chat assistant can't read, and a project plan with names and costs isn't something to upload to a random converter site. This skill gives your assistant **tested Python scripts** that run on your computer, read the real file and report exactly what's in it.

Works with **Claude Code, Claude.ai, ChatGPT, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI** and any agent that supports the open [Agent Skills](https://agentskills.io) format. The scripts are plain Python 3.9+ with no dependencies, need no Microsoft Project, and work offline.

**Guide and FAQ:** [lorchlabs.com/skills/mpp-file-viewer](https://lorchlabs.com/skills/mpp-file-viewer)

## What you get

One command (`convert.py "Office Move.mpp" -o converted`) makes a folder with:

- **`Office Move.html`**: a viewer in one file. Task list and Gantt chart side by side, with search, filters for late, critical and milestones, collapsible phases, zoom and every task's details. Opens in any browser, offline.
- **`Office Move.xlsx`**: Tasks, Resources and Assignments sheets with real dates, grouped phases, baselines, costs and your custom columns.
- **`Office Move.pdf`**: the Gantt chart, ready to print or email.

Plus CSV, Project XML (for ProjectLibre, Smartsheet and other planners), Markdown and JSON with `--to`, and a `conversion-report.csv` when you convert many files at once.

## Questions it answers

### How do I open an MPP file without Microsoft Project?
To open an MPP file without Microsoft Project, run `convert.py plan.mpp -o converted`. It makes a web page, an Excel file and a PDF you can open anywhere. Or just ask your assistant: it runs `info.py` first and tells you the dates, progress, phases, people and cost.

### How do I open an MPP file on a Mac?
Microsoft Project has no Mac version. The skill runs on macOS with any Python 3.9+: ask your assistant to open the file, or run `convert.py plan.mpp -o out` and open the .html in Safari or the .xlsx in Excel or Numbers.

### How do I convert MPP to Excel?
`convert.py plan.mpp -o out --to xlsx`. You get one row per task with ID, name, duration, start, finish, percent complete, predecessors, resource names, baseline, cost, notes and custom columns, and separate sheets for resources and assignments. Dates are real Excel dates you can sort and filter. Upload it to Google Sheets the same way.

### How do I save an MPP as PDF with the Gantt chart?
`convert.py plan.mpp -o out --to pdf`. The task list and bars run across landscape pages with the timeline on each page. Choose `--paper letter`, `a4`, `a3` or `tabloid`.

### What's late, and who is doing what?
`info.py plan.mpp --late` lists unfinished tasks whose finish date has passed. `--who "Ann" --from 2026-03-01 --to 2026-03-31` lists one person's month. `--critical`, `--milestones`, `--open` and `--find TEXT` work the same way and can be combined.

### How do I edit an MPP file without Microsoft Project?
`convert.py plan.mpp -o out --to xml` writes Project XML, which you can edit in ProjectLibre (free) or import into Smartsheet and other planners. It holds tasks, links, calendars, resources, assignments and baselines. It is Microsoft Project's own exchange format, but we haven't tried these files in Microsoft Project itself yet. Planners that don't take XML usually take the Excel file.

### What happened to my files when Project Online retired?
.mpp files you saved still work, and this skill opens them. Plans that were only online and never saved as .mpp aren't in a file; ask your Microsoft 365 administrator what was exported.

### Which Microsoft Project versions does it read?
Files from Project 2000, 2002, 2003, 2007, 2010, 2013, 2016, 2019, 2021, 2024 and Microsoft 365, including .mpt templates. Not Project 98 and older, and not files that need a password to open.

### Is it safe? Do my files get uploaded?
No upload when you install the skill: the scripts run on your computer (or in your AI tool's sandbox) and make no network requests. Only the optional hosted server receives your file, and it deletes it when the tool finishes. The web page holds everything in one file and its security policy blocks network requests. The original .mpp is only read, never changed.

A free **MPP file viewer**, **MPP to Excel converter**, **MPP to PDF converter** and **Microsoft Project reader** your AI assistant can run, with no upload and no Microsoft Project.

## How it compares

| | This skill | ProjectLibre | Online MPP viewers |
|---|---|---|---|
| Upload needed | No | No | Yes |
| Ask questions in plain words | Yes | No | No |
| Excel and PDF | Yes, whole folders at once | One plan at a time | Varies |
| Edit the plan | No, but it writes XML to edit elsewhere | Yes | Usually no |

## Example output

`info.py export-import-tracking.mpp`:

```text
# Project files: 1 read, 0 unreadable

## export-import-tracking.mpp

- Title: Export/Import Management System
- Dates: 2026-03-02 to 2026-09-08
- Tasks: 44 (12 summary, 7 milestones, 10 on the critical path)
- Progress: 37% complete; 14 done, 2 in progress, 16 not started
- Resources: 12, assignments: 55, links between tasks: 36
- Work: 2,888 hours, cost: zł190,960.00
- Also has: a baseline
- Calendar Export_Import_2026/2027 (project default): Mon-Fri 08:00-16:00; 20 exceptions, e.g. New Year: 2026-01-01

| ID | Top level | Start | Finish | % |
|---:|---|---|---|---:|
| 1 | PREPARATORY PHASE | 2026-03-02 | 2026-03-18 | 100 |
| 14 | EXECUTION PHASE | 2026-03-19 | 2026-08-13 | 35 |
| 30 | FINALIZATION PHASE | 2026-08-14 | 2026-09-08 | 0 |
```

## Install

### Claude Code

```text
/plugin marketplace add LorchZachery/mpp-file-viewer
/plugin install mpp-file-viewer@mpp-file-viewer
```

### Codex, Cursor, GitHub Copilot, Gemini CLI and other agents

```bash
npx skills add LorchZachery/mpp-file-viewer
```

This uses the open-source [`skills`](https://github.com/vercel-labs/skills) installer (needs Node.js) and asks which agents to install for.

### Claude.ai and the Claude desktop app

1. Download `mpp-file-viewer.zip` from this repo's [Releases](https://github.com/LorchZachery/mpp-file-viewer/releases) page.
2. In Claude, open **Customize > Skills** (on some plans and versions this is under **Settings**), choose **Add**, then **Upload skill**, and select the zip.
3. Turn the skill on. Skills need code execution enabled; on Team and Enterprise plans an admin may need to allow uploads.

### ChatGPT

1. Download `mpp-file-viewer.zip` from [Releases](https://github.com/LorchZachery/mpp-file-viewer/releases).
2. In ChatGPT, open **Skills** (at the time of writing: **Plugins** in the sidebar, then the **Skills** tab), choose **Add**, then **Upload from your computer**.
3. Skills in ChatGPT are currently available on Business, Enterprise, Healthcare and Edu workspaces, and a workspace admin may need to enable skill uploads. Menu names change; check OpenAI's help center if yours differ.

### Remote MCP server: ChatGPT, Claude and other apps, nothing to install

The same scripts also run as a free remote MCP server. No account, no sign-in:

```text
https://mpp-mcp.lorchlabs.com/mcp
```

- **ChatGPT**: open **Plugins**, choose **+**, then **Add custom MCP server**, paste the URL and pick **No authentication**. Then attach your file in a chat and ask.
- **Claude**: **Customize > Connectors > Add custom connector**, paste the URL, choose **No sign-in**.
- **Claude Code**: `claude mcp add --transport http mpp-file-viewer https://mpp-mcp.lorchlabs.com/mcp`
- **Codex**: `codex mcp add mpp-file-viewer --url https://mpp-mcp.lorchlabs.com/mcp`

ChatGPT passes attached files to the server. Other apps need a direct download link to the file, so for a file on your computer install the skill above instead.

With the server, your file is sent to it, processed in memory and deleted when the tool finishes. Results are deleted within an hour. Setup for VS Code, Cursor and other clients: [lorchlabs.com/mcp](https://lorchlabs.com/mcp).

### Manual install

Copy the `skills/mpp-file-viewer` folder into your agent's skills folder (for example `~/.claude/skills/` for Claude Code).

## How to use it

Point to your file and just ask, for example:

- "The contractor sent me an .mpp and I don't have Project. What's the schedule?"
- "Which tasks in this plan are late, and who owns them?"
- "Convert this .mpp to Excel so I can filter it."
- "Make a PDF of the Gantt chart on A3."
- "Convert every .mpp in the Projects folder to Excel and PDF."
- "Get this plan into ProjectLibre."

## The scripts

All in `skills/mpp-file-viewer/scripts/`, Python 3.9+ standard library only, each with `--help`, a Markdown report by default and `--json`:

| Script | What it does |
|---|---|
| `info.py` | Summary of a plan, and questions about it: late, critical, milestones, by person, by date, by text, one task in full, resources |
| `convert.py` | Write the web viewer, Excel, PDF, CSV, Project XML, Markdown and JSON; `--to` picks formats, `--paper` the PDF size |
| `find_files.py` | Find .mpp files in your usual folders when you don't remember where they are |

Inputs: `.mpp` and `.mpt` files, folders and `.zip` files. The files are only read, never changed, and `convert.py` won't overwrite earlier results unless you pass `--overwrite`, which replaces only files the tool made itself.

Run the tests with `python3 -m pytest -q tests` (or `python3 -m unittest discover -s tests`). They use real Project files (see `tests/fixtures/README.md`) and small files in the older layouts, and check tasks, links, calendars, people, costs, baselines, damaged and wrong files, and every output format.

## FAQ

**Are the dates recalculated?**
No. Every date, duration, cost and percentage is the one Microsoft Project saved in the file.

**Can it edit or save .mpp files?**
No. Use the Project XML instead: ProjectLibre can edit it. It is Microsoft Project's own exchange format, but we haven't tried these files in Microsoft Project itself yet.

**Does the PDF look like my view in Project?**
It has the same tasks and bars, but not your colors, fonts or column choice. The skill draws its own clean Gantt chart.

**What about custom columns, baselines and notes?**
All included: custom columns with the names you gave them (files from Project 2003 and older show Text1, Number2 and so on), the baseline dates, notes, constraints, deadlines and hyperlinks.

**What about a master plan with sub-projects?**
Each inserted sub-project shows as one row, since its tasks are in its own .mpp. Convert that file as well.

**Does it change my files?**
No. Everything is written to a new output folder.

## License

[MIT](LICENSE). See [NOTICE.md](NOTICE.md) for credits. Microsoft Project is a trademark of the Microsoft group of companies; this project is not affiliated with Microsoft.

More free skills from Lorch Labs: [PUB file converter (open Publisher files without Publisher)](https://github.com/LorchZachery/pub-file-converter) · [DWG to PDF converter (open CAD drawings without AutoCAD)](https://github.com/LorchZachery/dwg-to-pdf-converter) · [MSG file viewer (open .msg, PST and OLM without Outlook)](https://github.com/LorchZachery/msg-file-viewer) · [MBOX viewer (Gmail Takeout, convert MBOX to PDF)](https://github.com/LorchZachery/mbox-viewer) · [CSV to ICS converter](https://github.com/LorchZachery/csv-to-ics-converter) · [Wrapped for any app](https://github.com/LorchZachery/wrapped-anything) · [Photo date fixer (Google Takeout photo dates)](https://github.com/LorchZachery/photo-date-fixer) · [VCF contacts converter (CSV to VCF, merge duplicates)](https://github.com/LorchZachery/vcf-contacts-converter) · [Spotify all-time stats](https://github.com/LorchZachery/spotify-all-time-stats) · [GPX file fixer (merge, convert, reduce points)](https://github.com/LorchZachery/gpx-file-fixer) · [Printable topo map (GPX to PDF map)](https://github.com/LorchZachery/printable-topo-map) · [Backcountry trip planner (hiking time calculator)](https://github.com/LorchZachery/backcountry-trip-planner) · [App store age verification (Texas SB 2420, California AB 1043)](https://github.com/LorchZachery/app-store-age-verification) · [App business review (legal review and launch checklist)](https://github.com/LorchZachery/app-business-review) · [Android developer verification (package name and signing key)](https://github.com/LorchZachery/android-developer-verification)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
