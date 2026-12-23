# Getting .mpp files

## Where they come from

- **An email or a shared folder**: contractors, consultants and agencies often send the schedule as an `.mpp`. Save it to the computer first; a preview or a link isn't the file.
- **SharePoint, OneDrive or Teams**: open the folder, choose the file, then Download.
- **Microsoft Project on Windows**: File > Save As > Project (*.mpp).
- **Old backups**: `python3 scripts/find_files.py` looks through the usual folders for them. `.mpt` files are templates and open the same way.

## Project Online and the newer web apps

- Microsoft retired **Project Online** on September 30, 2026. The Project desktop app isn't affected, and .mpp files you already have still work.
- Plans that were only in Project Online are not in an .mpp until someone saves them from the desktop app. If nobody did before the retirement, ask the organization's Microsoft 365 administrator what was exported.
- **Planner** and **Project for the web** plans never were .mpp files. In Planner, use the plan's menu > Export plan to Excel.

## What to run for common requests

| Request | Command |
|---|---|
| Summary of one plan | `info.py plan.mpp` |
| A manager wants a PDF | `convert.py plan.mpp -o out --to pdf` |
| A client without Project wants to browse the plan | `convert.py plan.mpp -o out --to html`, then send the .html (it's one file) |
| Work with the tasks in Excel or Google Sheets | `convert.py plan.mpp -o out --to xlsx` |
| Move the plan to another planner | `convert.py plan.mpp -o out --to xml` |
| Archive every plan on a drive | `convert.py FOLDER -o out --to xlsx,pdf,xml` |
| What's overdue in all the plans | `info.py FOLDER --late` |

## Privacy

Plans often hold names, rates and costs. Everything runs on the user's computer (or the assistant's sandbox) and nothing is uploaded. Before sending a converted plan outside the company, check the Resources sheet and the notes: the outputs hold everything the .mpp held.
