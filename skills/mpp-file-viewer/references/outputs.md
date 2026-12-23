# What each output holds

`convert.py plan.mpp -o converted` makes `converted/plan/` with one file per format, and `converted/conversion-report.csv` with one line per input.

| Format | What it's for |
|---|---|
| `.html` | One file, opens in any browser, offline. Task list with a Gantt chart: search (tasks, people, notes), filters (not finished, late, critical path, milestones, nobody assigned), collapsible phases, zoom, and a detail panel for each task. Plus resources and project details. |
| `.xlsx` | Sheets for Tasks, Resources and Assignments. Real dates and numbers, phases grouped so they collapse, filter buttons on. Excel, Google Sheets, Numbers and LibreOffice open it. |
| `.pdf` | Gantt chart with the task list on the left, landscape, header on every page. `--paper letter` (default), `a4`, `a3`, `tabloid`. |
| `.csv` | `-tasks.csv`, `-resources.csv` and `-assignments.csv`, UTF-8. |
| `.xml` | Project XML: Microsoft Project, ProjectLibre and many online planners import it. |
| `.md` | The task list as a Markdown table, with notes. |
| `.json` | Everything, for programs. |

## Task columns

Always: ID, Outline, Task Name, Duration, Start, Finish, % Complete, Predecessors, Resource Names, Outline Level, Summary, Milestone, Critical, Unique ID.

Only when some task uses them: WBS, Work, Cost, Actual Start and Finish, Baseline Start and Finish, Constraint and its date, Deadline, Priority, Task Mode, Inactive, Hyperlink, Notes, and every custom column that has values (Text1, Flag3, Number2 and so on, with the name the plan gave them).

## How values are written

- **Dates** are what Project saved, in the plan's own time. There is no time zone in an .mpp.
- **Durations** use the plan's hours per day: `10 days`, `4 hrs`, `2 wks`. An `e` (`5 edays`) means elapsed time, nights and weekends included. A `?` means Project marked it as an estimate.
- **Predecessors** use the ID column: `12` is finish-to-start, `12SS` start-to-start, `12FF` finish-to-finish, `12SF` start-to-finish, `12FS+3d` waits three more days, `12FS-1d` overlaps by one.
- **Resource Names**: `Ann[50%], Crane` means Ann at half time and one crane.
- **Work** is in hours. **Cost** is in the plan's currency.
- **Critical** is the flag Project saved, not recalculated.

## Importing the XML

- **Microsoft Project**: File > Open, choose the .xml, "As a new project", then save as .mpp.
- **ProjectLibre**: File > Open, choose the .xml.
- **Online planners** (Smartsheet, monday.com, Asana, GanttPRO and others): look for "Import from Microsoft Project". Those that don't take XML usually take the .xlsx or .csv.

The XML has tasks, links with lags, calendars with holidays, resources with rates, assignments, baselines, constraints and custom columns. Not included: saved views, formatting, macros, custom column formulas and timesheet detail (work spread by day).
